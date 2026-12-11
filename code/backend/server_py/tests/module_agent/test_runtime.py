"""运行时层（Runtime）单测（04 设计 §2.3）

覆盖: 注册表与旧值归一化、纯函数解析（显式/默认/自动/白名单/工具降级）、
Agent 覆盖合并、专家运行时自检补证（AgentRunner）。
"""

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.tools import tool

from module_agent.runtimes import (
    get_runtime,
    legacy_exec_mode,
    list_runtimes,
    normalize_runtime_key,
    resolve_runtime,
)
from module_agent.runtimes.registry import merge_runtime_config
from module_agent.service.agent_runner import AgentRunner, ModeConfig, StopReason
from module_agent.service.mode_policy import ModeSignals, ToolAvailability, IntentSignal


class _Signals:
    def __init__(self, strong: bool = False, complex_: bool = False):
        self.is_strong = strong
        self.is_complex = complex_


# ── 注册表与旧值兼容 ────────────────────────────────────────────


def test_registry_has_three_runtimes():
    keys = [spec.key.value for spec in list_runtimes()]
    assert keys == ["fast", "thinking", "expert"]


@pytest.mark.parametrize(
    "legacy, expected",
    [("deep", "expert"), ("react", "thinking"), ("direct", "fast"), ("expert", "expert")],
)
def test_legacy_alias_normalized(legacy, expected):
    assert normalize_runtime_key(legacy) == expected


def test_unknown_runtime_is_empty():
    assert normalize_runtime_key("bogus") == ""
    assert get_runtime("bogus") is None


def test_legacy_exec_mode_projection():
    assert legacy_exec_mode("expert") == "deep"
    assert legacy_exec_mode("deep") == "deep"
    assert legacy_exec_mode("fast") == "fast"


# ── 解析策略（纯函数） ──────────────────────────────────────────


def test_explicit_expert_not_downgraded():
    decision = resolve_runtime("expert", _Signals(), ToolAvailability())
    assert decision.key == "expert"
    assert decision.exec_mode == "deep"


def test_agent_default_runtime_used_when_auto():
    decision = resolve_runtime(
        "auto", _Signals(), ToolAvailability(has_kb=True), agent_default="thinking"
    )
    assert decision.key == "thinking"


def test_agent_default_fast_stays_fast():
    decision = resolve_runtime(
        "auto", _Signals(complex_=True), ToolAvailability(has_kb=True), agent_default="fast"
    )
    assert decision.key == "fast"


def test_auto_complex_with_tools_goes_expert():
    decision = resolve_runtime("auto", _Signals(complex_=True), ToolAvailability(has_kb=True))
    assert decision.key == "expert"
    assert decision.runtime.evidence_loop is True


def test_auto_complex_without_tools_degrades_to_thinking():
    decision = resolve_runtime("auto", _Signals(complex_=True), ToolAvailability())
    assert decision.key == "thinking"
    assert "降级" in decision.reason


def test_thinking_strong_signal_upgrades_to_expert():
    decision = resolve_runtime(
        "thinking", _Signals(strong=True), ToolAvailability(has_web=True)
    )
    assert decision.key == "expert"


def test_allowlist_falls_back_to_default():
    decision = resolve_runtime(
        "expert",
        _Signals(),
        ToolAvailability(has_kb=True),
        agent_default="thinking",
        allowed=["fast", "thinking"],
    )
    assert decision.key == "thinking"
    assert "回落" in decision.reason


# ── Agent 覆盖合并 ──────────────────────────────────────────────


def test_agent_override_merges_into_runtime_default():
    spec = get_runtime("expert")
    cfg = merge_runtime_config(spec, {"max_loops": 9, "verify_rounds": 2})
    assert cfg.max_loops == 9
    assert cfg.verify_rounds == 2
    assert cfg.wall_clock_s == spec.wall_clock_s  # 未覆盖项保持运行时默认


def test_runtime_spec_to_mode_config_keeps_verify():
    mode = get_runtime("expert").to_mode_config()
    assert mode.verify_rounds == 1
    assert mode.runtime_key == "expert"


# ── 专家运行时自检补证（AgentRunner） ───────────────────────────


class _ScriptedModel(BaseChatModel):
    """按脚本依次返回 AIMessage 的假模型"""

    script: list[AIMessage] = []
    calls: int = 0

    @property
    def _llm_type(self) -> str:
        return "runtime-scripted"

    def bind_tools(self, tools, **kwargs):  # noqa: ANN001, ANN003
        return self

    def _generate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs) -> ChatResult:
        self.calls += 1
        idx = min(self.calls - 1, len(self.script) - 1)
        return ChatResult(generations=[ChatGeneration(message=self.script[idx])])

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        return self._generate(messages, stop, run_manager, **kwargs)


@tool
def echo(query: str) -> str:
    """回显输入（测试用假工具）"""
    return f"echo:{query}"


def _tool_call(name: str, call_id: str) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": {"query": "q"}, "id": call_id}],
    )


@pytest.mark.asyncio
async def test_expert_runtime_self_check_round():
    """专家运行时: 取证结束 → 自检补证一轮 → 再次结束"""
    llm = _ScriptedModel(
        script=[
            _tool_call("echo", "c1"),
            AIMessage(content="初步结论"),
            _tool_call("echo", "c2"),
            AIMessage(content="SELF_CHECK_OK"),
        ]
    )
    result = await AgentRunner().run(
        llm,
        [HumanMessage(content="问题")],
        [echo],
        ModeConfig(max_loops=6, max_model_calls=8, max_tool_calls=8, verify_rounds=1, runtime_key="expert"),
    )
    assert result.stop_reason is StopReason.COMPLETED
    assert result.usage["verifications"] == 1
    assert result.usage["tool_calls"] == 2
    assert result.usage["runtime"] == "expert"
    assert any(e.get("type") == "self_check" for e in result.events)


@pytest.mark.asyncio
async def test_thinking_runtime_no_self_check():
    """thinking 运行时 verify_rounds=0: 首次无工具调用即收尾"""
    llm = _ScriptedModel(script=[_tool_call("echo", "c1"), AIMessage(content="结论")])
    result = await AgentRunner().run(
        llm,
        [HumanMessage(content="问题")],
        [echo],
        ModeConfig(max_loops=4, max_model_calls=6, max_tool_calls=8, verify_rounds=0, runtime_key="thinking"),
    )
    assert result.usage["verifications"] == 0
    assert result.usage["model_calls"] == 2


def test_mode_signals_adapter_still_compatible():
    """mode_policy 的旧信号/工具类型与新策略兼容"""
    decision = resolve_runtime(
        "auto",
        ModeSignals(signals=frozenset({IntentSignal.COMPLEX.value})),
        ToolAvailability(has_kb=True),
    )
    assert decision.key == "expert"
