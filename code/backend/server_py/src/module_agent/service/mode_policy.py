"""运行时时序解析器(模式即 Agent + 运行时切换, REQ-019 设计 §2.2 / 04 设计 §2.3)

历史沿革: 本文件原为「两级模式解析器(requested_mode → exec_mode)」; 自运行时层落地后,
解析产物升级为 **运行时(Runtime)**, `exec_mode` 退化为兼容投影:

- `requested_mode`: 用户选择(auto / fast / thinking / expert)，含旧值兼容
- `runtime`: 实际执行内核(fast / thinking / expert)
- `exec_mode`: 旧执行模式投影(fast / thinking / deep)，供存量接口与用量口径继续使用

**纯函数, 无 IO, 可单测**。解析规则委托 `module_agent.runtimes.policy.resolve_runtime`,
本文件只保留旧类型与旧入口，避免调用方大改。

硬规则(设计 §2.2):
1. 纯函数、无 IO;
2. 必须产出决策理由(前端展示"本次为什么用这个运行时");
3. 降级必须显式: 工具不可用时不得进入 expert;
4. 用户显式选择的运行时不得被自动降级(fast 不升级; 自动升级只发生在 auto/thinking)。
"""

from dataclasses import dataclass, field
from enum import StrEnum

from module_agent.agents.builtin import ChatModeConfig
from module_agent.runtimes.base import RuntimeDecision, RuntimeKey
from module_agent.runtimes.policy import resolve_runtime


class RequestedMode(StrEnum):
    """用户请求的模式(auto 为意图自动, 其余为显式运行时)"""

    AUTO = "auto"
    FAST = "fast"
    THINKING = "thinking"
    EXPERT = "expert"


class ExecMode(StrEnum):
    """旧执行模式投影(deep 为 expert 运行时的历史名称)"""

    FAST = "fast"
    THINKING = "thinking"
    DEEP = "deep"


class IntentSignal(StrEnum):
    """意图信号(设计 §2.2)"""

    SIMPLE = "simple"              # 简单单问
    COMPLEX = "complex"            # 复合问题
    CROSS_SOURCE = "cross_source"  # 需要多源交叉
    EXPLICIT_DEEP = "explicit_deep"  # 显式要求"深度思考"
    HISTORY_FALLBACK = "history_fallback"  # 历史轮次回退意图
    STRONG = "strong"              # 强信号(触发 expert)


@dataclass(frozen=True)
class ModeSignals:
    """意图信号集合"""

    signals: frozenset[str] = field(default_factory=frozenset)

    def has(self, signal: str) -> bool:
        return signal in self.signals

    @property
    def is_complex(self) -> bool:
        """复合问题或需多源交叉"""
        return bool(
            self.signals
            & {IntentSignal.COMPLEX.value, IntentSignal.CROSS_SOURCE.value}
        )

    @property
    def is_strong(self) -> bool:
        """强信号: 显式深度 / 多源交叉失败 / 历史回退"""
        return bool(
            self.signals
            & {
                IntentSignal.EXPLICIT_DEEP.value,
                IntentSignal.CROSS_SOURCE.value,
                IntentSignal.HISTORY_FALLBACK.value,
            }
        )


@dataclass(frozen=True)
class ToolAvailability:
    """工具可用性(决定是否允许进入专家运行时)"""

    has_kb: bool = False       # 有可用知识库
    has_web: bool = False      # 已开启联网
    has_sandbox: bool = False  # 沙箱已启用且配置完整

    @property
    def any_tool(self) -> bool:
        """是否有任何可调用工具"""
        return self.has_kb or self.has_web or self.has_sandbox

    @property
    def can_deep(self) -> bool:
        """专家运行时必须有工具可调, 否则预算白白消耗"""
        return self.has_kb or self.has_web or self.has_sandbox


@dataclass(frozen=True)
class ModeDecision:
    """运行时解析结果(旧字段保持可用, `runtime` 为新增权威字段)"""

    exec_mode: ExecMode
    mode_reason: str
    requested_mode: RequestedMode
    config: ChatModeConfig
    runtime: RuntimeKey = RuntimeKey.FAST

    @property
    def runtime_key(self) -> str:
        """运行时键(fast / thinking / expert)"""
        return self.runtime.value

    @property
    def evidence_loop(self) -> bool:
        """是否需要进入取证/工具循环(由运行时声明)"""
        from module_agent.runtimes.registry import get_runtime

        spec = get_runtime(self.runtime.value)
        return bool(spec and spec.evidence_loop)


def resolve_mode(
    requested_mode: str,
    signals: ModeSignals,
    tools: ToolAvailability,
    config_of: "callable[[str], ChatModeConfig | None]",
    *,
    agent_default: str | None = None,
    allowed: list[str] | None = None,
) -> ModeDecision:
    """解析运行时(纯函数, 兼容旧入口)

    :param requested_mode: 用户请求的模式(auto/fast/thinking/expert, 兼容旧 deep)
    :param signals: 意图信号
    :param tools: 工具可用性
    :param config_of: 取 Agent 覆盖项的回调(入参为运行时键或旧执行模式键)
    :param agent_default: Agent 默认运行时(未显式请求时生效)
    :param allowed: Agent 开放的运行时白名单
    :return: ModeDecision(含 runtime 与旧 exec_mode 投影)
    """
    decision: RuntimeDecision = resolve_runtime(
        requested_mode,
        signals,
        tools,
        agent_default=agent_default,
        allowed=allowed,
        config_of=config_of,
    )
    requested = _normalize_requested(decision.requested)
    return ModeDecision(
        exec_mode=ExecMode(decision.exec_mode),
        mode_reason=decision.reason,
        requested_mode=requested,
        config=decision.config,
        runtime=decision.runtime.key,
    )


def _normalize_requested(raw: str | None) -> RequestedMode:
    """归一化请求模式; 未知值按 auto 处理"""
    if not raw:
        return RequestedMode.AUTO
    try:
        return RequestedMode(raw)
    except ValueError:
        return RequestedMode.AUTO
