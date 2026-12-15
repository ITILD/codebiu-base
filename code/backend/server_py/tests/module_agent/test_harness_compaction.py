"""上下文自动压缩(REQ-019 批次 7): token 预算 / 滚动摘要 / 裁剪兜底 / 工作集保工具组"""

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from module_agent.service import context_compaction as cc
from module_ai.utils.llm.limits import count_tokens, messages_tokens


class _SummaryModel(BaseChatModel):
    """记录提示词并按脚本回复的假摘要模型(fail=True 时模拟摘要失败)"""

    replies: list[str] = []
    prompts: list[str] = []
    fail: bool = False

    @property
    def _llm_type(self) -> str:
        return "summary-scripted"

    def _generate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs) -> ChatResult:
        if self.fail:
            raise RuntimeError("summary backend down")
        prompt = str(getattr(messages[-1], "content", ""))
        self.prompts.append(prompt)
        reply = self.replies[min(len(self.prompts) - 1, len(self.replies) - 1)]
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=reply))])

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        return self._generate(messages, stop, run_manager, **kwargs)


def _msg(msg_id: str, role: str, text: str) -> BaseMessage:
    extra = {cc.MSG_ID_KEY: msg_id}
    cls = HumanMessage if role == "user" else AIMessage
    return cls(content=text, additional_kwargs=extra)


def _history(n: int, chars: int = 300) -> list[BaseMessage]:
    return [
        _msg(f"m{i}", "user" if i % 2 == 0 else "assistant", f"消息{i:02d}" * (chars // 4))
        for i in range(1, n + 1)
    ]


@pytest.fixture(autouse=True)
def _isolate_cache():
    cc.clear_compaction_cache()
    yield
    cc.clear_compaction_cache()


def test_budget_derivation():
    assert cc.history_token_budget(None, "sys") == cc.DEFAULT_HISTORY_BUDGET
    assert cc.history_token_budget(8000, "sys") == (
        8000 - count_tokens("sys") - max(cc.MIN_OUTPUT_RESERVE, int(8000 * cc.OUTPUT_RESERVE_RATIO)) - cc.TOOL_HEADROOM
    )
    assert cc.history_token_budget(1000, "sys") == cc.MIN_BUDGET  # 下限保护
    assert cc.history_token_budget(8000, "sys", override=1234) == 1234  # 智能体覆盖优先
    assert cc.working_set_budget(8000, 3000) == 8000 - max(cc.MIN_OUTPUT_RESERVE, 1200)
    assert cc.working_set_budget(None, 3000) == 6000


@pytest.mark.asyncio
async def test_compact_history_noop_under_budget():
    history = _history(4)
    result = await cc.compact_history("c1", history, _SummaryModel(), 6000)
    assert result.compacted is False
    assert result.messages == history
    assert result.summary_block() == ""


@pytest.mark.asyncio
async def test_compact_history_summarizes_older_and_keeps_recent():
    history = _history(12)
    model = _SummaryModel(replies=["用户目标: 完成报表; 已完成: 数据清洗; 未决: 导出"])
    budget = messages_tokens(history) // 3
    result = await cc.compact_history("c1", history, model, budget)

    assert result.compacted is True and result.fallback is False
    assert len(result.messages) >= cc.RECENT_KEEP_MESSAGES
    assert result.messages == history[len(history) - len(result.messages):]  # 原样保留最近消息
    assert result.dropped == 12 - len(result.messages)
    assert result.summary.startswith("用户目标")
    assert cc.SUMMARY_MARKER in result.summary_block() and "已自动压缩" in result.summary_block()
    assert result.tokens_after < result.tokens_before
    assert "消息01" in model.prompts[0] and "(无)" in model.prompts[0]

    # 滚动增量: 已覆盖消息不重复摘要, 只摘要新落入 older 的消息并带上既有摘要
    extended = history + [
        _msg("m13", "user", "补充约束: 必须用中文" * 30),  # 新消息落入 older 才触发增量摘要
        _msg("m14", "assistant", "收到" * 60),
        _msg("m15", "user", "继续" * 60),
    ]
    budget2 = messages_tokens(extended) // 3
    result2 = await cc.compact_history("c1", extended, model, budget2)
    assert result2.compacted is True
    assert len(model.prompts) == 2
    assert "用户目标: 完成报表" in model.prompts[1]  # 既有摘要作为 previous
    transcript2 = model.prompts[1].split("新增对话:")[-1]
    assert "消息10" in transcript2 and "消息01" not in transcript2  # 只增量摘要新落入 older 的消息


@pytest.mark.asyncio
async def test_compact_history_falls_back_to_trim_when_summary_fails():
    history = _history(10)
    result = await cc.compact_history("c1", history, _SummaryModel(fail=True), 700)
    assert result.compacted is True and result.fallback is True
    assert result.summary == "" and result.summary_block() == ""
    assert result.dropped > 0
    assert messages_tokens(result.messages) <= 700
    assert result.messages == history[len(history) - len(result.messages):]


def _working_set() -> list[BaseMessage]:
    return [
        SystemMessage(content="系统提示"),
        HumanMessage(content="问题" * 1500),
        AIMessage(content="", tool_calls=[{"name": "a", "args": {"q": "1"}, "id": "t1"}]),
        ToolMessage(content="早期结果" * 1000, tool_call_id="t1"),
        AIMessage(content="中间结论" * 500),
        AIMessage(content="", tool_calls=[{"name": "b", "args": {"q": "2"}, "id": "t2"}]),
        ToolMessage(content="最近结果", tool_call_id="t2"),
    ]


@pytest.mark.asyncio
async def test_compact_working_set_keeps_tool_group_and_merges_summary_into_system():
    messages = _working_set()
    model = _SummaryModel(replies=["摘要A", "摘要B"])
    result = await cc.compact_working_set(messages, model, 800)
    assert result.compacted is True and result.fallback is False
    assert result.dropped == 4
    # 尾部完整的工具调用组原样保留(对象同一), 不破坏 tool_calls / ToolMessage 配对
    assert result.messages[1:] == messages[5:]
    head = result.messages[0]
    assert isinstance(head, SystemMessage)
    assert head.content.startswith("系统提示") and "摘要A" in head.content and cc.SUMMARY_MARKER in head.content
    transcript = model.prompts[0].split("新增对话:")[-1]
    assert "问题" in transcript and "最近结果" not in transcript

    # 再次压缩: 既有摘要并入 system 的块被识别为 previous, 不丢任务状态
    bigger = result.messages[:1] + [HumanMessage(content="新问题" * 3000)] + result.messages[1:]
    result2 = await cc.compact_working_set(bigger, model, 800)
    assert result2.compacted is True
    assert "摘要A" in model.prompts[1] and "摘要B" in result2.messages[0].content


@pytest.mark.asyncio
async def test_compact_working_set_fallback_keeps_tool_group():
    messages = _working_set()
    result = await cc.compact_working_set(messages, _SummaryModel(fail=True), 800)
    assert result.compacted is True and result.fallback is True
    assert result.messages[0] == messages[0]
    assert result.messages[-2:] == messages[-2:]  # 裁剪也不动尾部工具组
    assert result.tokens_after < result.tokens_before
