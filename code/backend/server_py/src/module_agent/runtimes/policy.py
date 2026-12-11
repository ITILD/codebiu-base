"""运行时解析策略：请求运行时 + 意图信号 + 工具可用性 → 运行时决策

**纯函数、无 IO、可单测**（04 设计 §2.3 / 05 设计 §2.4）。

解析顺序（优先级从高到低）:
1. 用户显式指定运行时（请求体 `runtime`，fast/thinking/expert）——不允许被自动降级;
2. Agent 默认运行时（Agent 清单 `default_runtime`）——动态 Agent 的默认思维流程;
3. `auto` 意图解析——简单单问→fast、复合且有工具→expert、无工具→thinking。

硬规则:
- 显式选择 fast 不被自动升级;
- 显式 thinking 命中强信号可升级为 expert（长思考检查）;
- 无任何可用工具时不得进入 expert（没有工具可调, 预算白白消耗）。
"""

from module_agent.runtimes.base import RuntimeDecision, RuntimeKey, RuntimeSpec
from module_agent.runtimes.registry import (
    get_runtime,
    merge_runtime_config,
    normalize_runtime_key,
)

#: 显式可选的运行时（auto 不在此列）
_EXPLICIT = {RuntimeKey.FAST.value, RuntimeKey.THINKING.value, RuntimeKey.EXPERT.value}


def resolve_runtime(
    requested: str | None,
    signals,
    tools,
    *,
    agent_default: str | None = None,
    allowed: list[str] | None = None,
    config_of=None,
) -> RuntimeDecision:
    """解析运行时（纯函数）

    :param requested: 请求运行时（auto / fast / thinking / expert / 旧 deep）
    :param signals: 意图信号（需提供 `is_complex` / `is_strong` 属性）
    :param tools: 工具可用性（需提供 `any_tool` / `can_deep` 属性）
    :param agent_default: Agent 默认运行时（未显式请求时生效）
    :param allowed: Agent 开放的运行时白名单（None=不限制）
    :param config_of: 取 Agent 覆盖项的回调（入参为运行时键, 返回 dict / ChatModeConfig / None）
    :return: RuntimeDecision
    """
    raw = str(requested or "").strip().lower()
    normalized = normalize_runtime_key(raw)
    explicit = normalized if (raw not in ("", "auto") and normalized in _EXPLICIT) else ""

    default_key = normalize_runtime_key(agent_default)
    is_complex = bool(getattr(signals, "is_complex", False))
    is_strong = bool(getattr(signals, "is_strong", False))
    any_tool = bool(getattr(tools, "any_tool", False))
    can_deep = bool(getattr(tools, "can_deep", False))

    if explicit:
        spec, reason, requested_label = _by_explicit(explicit, is_strong, any_tool)
    elif default_key in _EXPLICIT:
        spec, reason, requested_label = _by_default(default_key, is_strong, any_tool)
    else:
        spec, reason, requested_label = _by_auto(is_complex, can_deep)

    # 白名单收口: 智能体只开放部分运行时时, 回落到默认/首个开放项
    spec, reason = _apply_allowlist(spec, reason, allowed, default_key)

    override = _override_of(config_of, spec)
    config = merge_runtime_config(spec, override)
    return RuntimeDecision(
        runtime=spec,
        requested=requested_label,
        reason=reason,
        config=config,
    )


def _by_explicit(key: str, is_strong: bool, any_tool: bool) -> tuple[RuntimeSpec, str, str]:
    """用户显式指定运行时"""
    if key == RuntimeKey.FAST.value:
        return (
            get_runtime(key),
            "用户显式选择快速运行时, 不做自动升级",
            RuntimeKey.FAST.value,
        )
    if key == RuntimeKey.EXPERT.value:
        return (
            get_runtime(key),
            "用户显式选择专家运行时, 保持长思考检查",
            RuntimeKey.EXPERT.value,
        )
    # thinking: 强信号且有工具时升级为专家（长思考检查）
    if is_strong and any_tool:
        return (
            get_runtime(RuntimeKey.EXPERT.value),
            "用户选择思考运行时且命中强信号, 升级为专家运行时(长思考检查)",
            RuntimeKey.THINKING.value,
        )
    if not any_tool:
        return (
            get_runtime(key),
            "无可用工具, 专家运行时无意义, 降级为仅检索+自答",
            RuntimeKey.THINKING.value,
        )
    return (
        get_runtime(key),
        "用户显式选择思考运行时, 保持思考档",
        RuntimeKey.THINKING.value,
    )


def _by_default(key: str, is_strong: bool, any_tool: bool) -> tuple[RuntimeSpec, str, str]:
    """未显式请求时按 Agent 默认运行时执行（沿用升级/降级规则）"""
    if key == RuntimeKey.FAST.value:
        return (
            get_runtime(key),
            "智能体默认运行时为快速: 固定流程直答, 不开启思考",
            RuntimeKey.FAST.value,
        )
    if key == RuntimeKey.EXPERT.value:
        return (
            get_runtime(key),
            "智能体默认运行时为专家: 长思考检查",
            RuntimeKey.EXPERT.value,
        )
    if is_strong and any_tool:
        return (
            get_runtime(RuntimeKey.EXPERT.value),
            "智能体默认思考运行时且命中强信号, 升级为专家运行时(长思考检查)",
            RuntimeKey.THINKING.value,
        )
    if not any_tool:
        return (
            get_runtime(key),
            "智能体默认思考运行时但无可用工具, 降级为仅检索+自答",
            RuntimeKey.THINKING.value,
        )
    return (
        get_runtime(key),
        "智能体默认思考运行时: 有界 ReAct 多轮取证",
        RuntimeKey.THINKING.value,
    )


def _by_auto(is_complex: bool, can_deep: bool) -> tuple[RuntimeSpec, str, str]:
    """auto: 按意图信号与工具可用性自动选择"""
    if not is_complex:
        return (
            get_runtime(RuntimeKey.FAST.value),
            "简单单问, 自动选择快速运行时",
            "auto",
        )
    if can_deep:
        return (
            get_runtime(RuntimeKey.EXPERT.value),
            "复合问题且工具齐备, 自动升级为专家运行时(深度执行)",
            "auto",
        )
    return (
        get_runtime(RuntimeKey.THINKING.value),
        "复合问题但无任何可用工具, 降级为多轮检索补查, 不进工具循环",
        "auto",
    )


def _apply_allowlist(
    spec: RuntimeSpec, reason: str, allowed: list[str] | None, default_key: str
) -> tuple[RuntimeSpec, str]:
    """运行时白名单收口（None/空 = 不限制）"""
    if not allowed:
        return spec, reason
    normalized_allowed = [k for k in (normalize_runtime_key(a) for a in allowed) if k]
    if not normalized_allowed or spec.key.value in normalized_allowed:
        return spec, reason
    fallback = default_key if default_key in normalized_allowed else normalized_allowed[0]
    fallback_spec = get_runtime(fallback)
    if fallback_spec is None:
        return spec, reason
    return (
        fallback_spec,
        f"{reason}（智能体仅开放 {'/'.join(normalized_allowed)}, 回落为{fallback_spec.name}运行时）",
    )


def _override_of(config_of, spec: RuntimeSpec) -> dict | None:
    """取 Agent 覆盖项: 先按运行时键, 再按旧执行模式键（存量 chat_modes 兼容）"""
    if config_of is None:
        return None
    for key in (spec.key.value, spec.legacy_exec_mode):
        try:
            value = config_of(key)
        except Exception:
            continue
        if value is None:
            continue
        if isinstance(value, dict):
            return value
        dump = getattr(value, "model_dump", None)
        if callable(dump):
            return dump()
    return None
