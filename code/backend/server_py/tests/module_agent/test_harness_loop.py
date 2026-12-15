"""运行时循环 harness 增强(REQ-019 批次 7): 只读工具并行 / 钩子拒绝与改写 / 坏参数回填 / 运行中压缩"""

import asyncio
from types import SimpleNamespace

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.tools import StructuredTool

from module_agent.service import context_compaction as cc
from module_agent.service.agent_runner import AgentRunner, ModeConfig, StopReason
from module_agent.service.runner import AgentRunnerService
from module_agent.service.skill_runtime import SkillContext
from module_agent.skills import hooks


class _ScriptedModel(BaseChatModel):
    """按脚本依次返回消息; astream 与 ainvoke 同一口径(供 ReAct 循环与摘要复用)"""

    script: list[AIMessage] = []
    calls: int = 0

    @property
    def _llm_type(self) -> str:
        return "harness-scripted"

    def bind_tools(self, tools, **kwargs):  # noqa: ANN001, ANN003
        return self

    def _next(self) -> AIMessage:
        idx = min(self.calls, len(self.script) - 1)
        self.calls += 1
        return self.script[idx]

    def _generate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self._next())])

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        return self._generate(messages, stop, run_manager, **kwargs)


def _call(name: str, call_id: str, args=None) -> dict:
    return {"name": name, "args": args if args is not None else {"x": "1"}, "id": call_id}


def _invalid_call(name: str, call_id: str) -> dict:
    return {"name": name, "args": "{bad json", "id": call_id, "error": "Expecting value"}


def _tool(name: str, parallel: bool, state: dict, delay: float = 0.05):
    async def run(x: str) -> str:
        state["active"] = state.get("active", 0) + 1
        state["peak"] = max(state.get("peak", 0), state["active"])
        state["invoked"] = state.get("invoked", []) + [name]
        await asyncio.sleep(delay)
        state["active"] -= 1
        return f"{name}:{x}"

    return StructuredTool.from_function(
        coroutine=run, name=name, description=f"{name} 测试工具",
        metadata={"skill_manifest": SimpleNamespace(name=name.upper(), nature="static", parallel_safe=parallel)},
    )


def _service() -> AgentRunnerService:
    # _run_loop 不依赖注入的 DAO/服务; 跳过构造器避免触库
    return AgentRunnerService.__new__(AgentRunnerService)


async def _drain(gen) -> dict:
    events = []
    async for item in gen:
        events.append(item)
    return {
        "events": events,
        "tool_events": [e for e in events if e.data and e.data.get("tool_name")],
        "status": [e.content for e in events if not e.data and "压缩" in e.content],
    }


@pytest.fixture(autouse=True)
def _isolate():
    hooks.clear_tool_hooks()
    cc.clear_compaction_cache()
    yield
    hooks.clear_tool_hooks()
    cc.clear_compaction_cache()


@pytest.mark.asyncio
async def test_readonly_tools_run_in_parallel_and_results_keep_order():
    state: dict = {}
    tools = [_tool("read_a", True, state), _tool("read_b", True, state)]
    llm = _ScriptedModel(script=[
        AIMessage(content="", tool_calls=[_call("read_a", "c1"), _call("read_b", "c2")]),
        AIMessage(content="完成"),
    ])
    messages: list = [SystemMessage(content="S"), HumanMessage(content="Q")]
    out = await _drain(_service()._run_loop(llm, messages, tools, SkillContext(user_id="u", entry="agent"), max_rounds=3))

    assert state["peak"] == 2  # 真并行
    assert [e.data["tool_name"] for e in out["tool_events"][:2]] == ["read_a", "read_b"]
    assert all(e.data["parallel"] is True for e in out["tool_events"][:2])
    tool_msgs = [m for m in messages if isinstance(m, ToolMessage)]
    assert [m.tool_call_id for m in tool_msgs] == ["c1", "c2"]
    assert [m.content for m in tool_msgs] == ["read_a:1", "read_b:1"]


@pytest.mark.asyncio
async def test_write_tools_stay_sequential():
    state: dict = {}
    tools = [_tool("write_a", False, state), _tool("write_b", False, state)]
    llm = _ScriptedModel(script=[
        AIMessage(content="", tool_calls=[_call("write_a", "c1"), _call("write_b", "c2")]),
        AIMessage(content="完成"),
    ])
    out = await _drain(_service()._run_loop(llm, [SystemMessage(content="S"), HumanMessage(content="Q")], tools, SkillContext(user_id="u", entry="agent"), max_rounds=3))
    assert state["peak"] == 1 and state["invoked"] == ["write_a", "write_b"]
    assert all(e.data["parallel"] is False for e in out["tool_events"][:2])


@pytest.mark.asyncio
async def test_hooks_deny_and_override():
    state: dict = {}
    tools = [_tool("read_a", True, state), _tool("read_b", True, state)]
    hooks.register_tool_hooks("read_a", before=lambda ctx: "超出今日配额")
    hooks.register_tool_hooks("read_b", after=lambda ctx, result: f"OVERRIDE<{result}>")
    llm = _ScriptedModel(script=[
        AIMessage(content="", tool_calls=[_call("read_a", "c1"), _call("read_b", "c2")]),
        AIMessage(content="完成"),
    ])
    messages: list = [SystemMessage(content="S"), HumanMessage(content="Q")]
    await _drain(_service()._run_loop(llm, messages, tools, SkillContext(user_id="u", entry="agent"), max_rounds=3))
    tool_msgs = [m for m in messages if isinstance(m, ToolMessage)]
    assert tool_msgs[0].content == "工具调用被钩子拒绝: 超出今日配额"
    assert "read_a" not in state["invoked"]  # 拒绝后未执行
    assert tool_msgs[1].content == "OVERRIDE<read_b:1>"


@pytest.mark.asyncio
async def test_invalid_tool_call_is_reported_back_for_retry():
    state: dict = {}
    tools = [_tool("read_a", True, state)]
    llm = _ScriptedModel(script=[
        AIMessage(content="", invalid_tool_calls=[_invalid_call("read_a", "c1")]),  # 参数未通过解析
        AIMessage(content="", tool_calls=[_call("read_a", "c2")]),  # 模型修正后重试
        AIMessage(content="已修正"),
    ])
    messages: list = [SystemMessage(content="S"), HumanMessage(content="Q")]
    await _drain(_service()._run_loop(llm, messages, tools, SkillContext(user_id="u", entry="agent"), max_rounds=4))
    tool_msgs = [m for m in messages if isinstance(m, ToolMessage)]
    assert "参数解析失败" in tool_msgs[0].content and tool_msgs[0].tool_call_id == "c1"
    assert tool_msgs[1].content == "read_a:1"
    assert state["invoked"] == ["read_a"]


@pytest.mark.asyncio
async def test_mid_loop_compaction_keeps_tool_group_and_emits_status():
    state: dict = {}
    tools = [_tool("read_a", True, state)]
    llm = _ScriptedModel(script=[
        AIMessage(content="", tool_calls=[_call("read_a", "c1")]),
        AIMessage(content="早期对话摘要"),
        AIMessage(content="最终答案"),
    ])
    messages: list = [SystemMessage(content="S"), HumanMessage(content="很长的历史" * 800)]
    out = await _drain(
        _service()._run_loop(llm, messages, tools, SkillContext(user_id="u", entry="agent"), max_rounds=3, context_budget=600)
    )
    assert len(out["status"]) == 1 and "运行中" in out["status"][0]
    assert isinstance(messages[0], SystemMessage)
    assert messages[0].content.startswith("S") and "早期对话摘要" in messages[0].content
    # 尾部工具调用组完整保留: AI(tool_calls) → ToolMessage → 最终答案
    assert isinstance(messages[1], AIMessage) and messages[1].tool_calls
    assert isinstance(messages[2], ToolMessage) and messages[3].content == "最终答案"


@pytest.mark.asyncio
async def test_generic_runner_parallel_batch_and_budget_guard():
    state: dict = {}
    tools = [_tool("read_a", True, state), _tool("read_b", True, state)]
    llm = _ScriptedModel(script=[
        AIMessage(content="", tool_calls=[_call("read_a", "c1"), _call("read_b", "c2")]),
        AIMessage(content="结论"),
    ])
    result = await AgentRunner().run(
        llm, [HumanMessage(content="q")], tools,
        ModeConfig(max_loops=3, max_model_calls=4, max_tool_calls=4, verify_rounds=0, runtime_key="thinking"),
    )
    assert state["peak"] == 2 and result.usage["tool_calls"] == 2
    assert [tc["status"] for tc in result.tool_calls] == ["success", "success"]
    assert any(e.get("parallel") is True for e in result.events if e.get("type") == "tool_call")

    # 预算不足容纳整批时退回串行路径: 第 2 个调用触顶即停(保留已得证据)
    state2: dict = {}
    tools2 = [_tool("read_a", True, state2), _tool("read_b", True, state2)]
    llm2 = _ScriptedModel(script=[AIMessage(content="", tool_calls=[_call("read_a", "c1"), _call("read_b", "c2")])])
    result2 = await AgentRunner().run(
        llm2, [HumanMessage(content="q")], tools2,
        ModeConfig(max_loops=3, max_model_calls=4, max_tool_calls=1, verify_rounds=0, runtime_key="thinking"),
    )
    assert result2.stop_reason is StopReason.TOOL_BUDGET and state2["invoked"] == ["read_a"]


@pytest.mark.asyncio
async def test_generic_runner_hook_deny_and_invalid_tool_call():
    state: dict = {}
    tools = [_tool("read_a", True, state)]
    hooks.register_tool_hooks("read_a", before=lambda ctx: "blocked")
    llm = _ScriptedModel(script=[
        AIMessage(content="", invalid_tool_calls=[_invalid_call("read_a", "c1")]),  # 解析失败 → 回填重试
        AIMessage(content="", tool_calls=[_call("read_a", "c2")]),  # 重试命中钩子拒绝
        AIMessage(content="done"),
    ])
    result = await AgentRunner().run(
        llm, [HumanMessage(content="q")], tools,
        ModeConfig(max_loops=4, max_model_calls=5, max_tool_calls=4, verify_rounds=0, runtime_key="thinking"),
    )
    # 解析失败的调用不消耗工具预算, 仅计入事件
    assert result.tool_calls[0]["name"] == "read_a" and "钩子拒绝" in result.tool_calls[0]["result_preview"]
    assert result.tool_calls[0]["status"] == "failed"
    assert any("参数不合法" in str(e.get("content")) for e in result.events if e.get("type") == "tool_call")
    assert result.usage["tool_calls"] == 1  # 解析失败的那次不计工具预算
    assert state.get("invoked", []) == []
