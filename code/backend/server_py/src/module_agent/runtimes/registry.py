"""运行时注册表：内置运行时的唯一事实源与旧值归一化

规则（04 设计 §2.3）:
1. 运行时声明写在本文件（代码 Manifest），只读暴露给接口/前端，不允许运行时改写;
2. 旧执行模式 `fast / thinking / deep` 全部归一化为运行时 `fast / thinking / expert`
   （`deep` → `expert`），保证存量会话、用量记录与客户端不被破坏;
3. 新增运行时 = 在此登记一条 `RuntimeSpec`，不改 Agent 与问答图（开闭原则）。
"""

from module_agent.runtimes.base import RuntimeKey, RuntimeKernel, RuntimeSpec

#: 旧值 → 运行时键（含历史别名与内核名）
_LEGACY_ALIASES: dict[str, str] = {
    "deep": RuntimeKey.EXPERT.value,
    "direct": RuntimeKey.FAST.value,
    "react": RuntimeKey.THINKING.value,
}

#: 内置运行时（顺序即前端展示顺序）
_RUNTIMES: dict[str, RuntimeSpec] = {
    RuntimeKey.FAST.value: RuntimeSpec(
        key=RuntimeKey.FAST,
        name="快速",
        description="固定检索 + 直答：不进工具循环, 模型不开启思考",
        kernel=RuntimeKernel.DIRECT,
        legacy_exec_mode="fast",
        evidence_loop=False,
        verify_rounds=0,
        search_rounds=1,
        prefer_rerank=False,
        think_level="off",
        max_loops=1,
        max_model_calls=1,
        max_tool_calls=0,
        wall_clock_s=30,
    ),
    RuntimeKey.THINKING.value: RuntimeSpec(
        key=RuntimeKey.THINKING,
        name="思考",
        description="有界 ReAct：多轮取证 + 精排融合, 模型默认开启思考",
        kernel=RuntimeKernel.REACT,
        legacy_exec_mode="thinking",
        evidence_loop=True,
        verify_rounds=0,
        search_rounds=2,
        prefer_rerank=True,
        think_level="low",
        max_loops=4,
        max_model_calls=6,
        max_tool_calls=8,
        wall_clock_s=60,
    ),
    RuntimeKey.EXPERT.value: RuntimeSpec(
        key=RuntimeKey.EXPERT,
        name="专家",
        description="长思考检查：有界取证后自检补证, 再交叉复核后作答",
        kernel=RuntimeKernel.EXPERT,
        legacy_exec_mode="deep",
        evidence_loop=True,
        verify_rounds=1,
        search_rounds=3,
        prefer_rerank=True,
        think_level="high",
        max_loops=6,
        max_model_calls=8,
        max_tool_calls=12,
        wall_clock_s=90,
    ),
}

RUNTIME_REGISTRY: dict[str, RuntimeSpec] = _RUNTIMES


def normalize_runtime_key(raw: str | None) -> str:
    """归一化运行时键；未知值返回空串（由调用方按默认运行时处理）"""
    if not raw:
        return ""
    key = str(raw).strip().lower()
    if key in RUNTIME_REGISTRY:
        return key
    return _LEGACY_ALIASES.get(key, "")


def get_runtime(raw: str | None) -> RuntimeSpec | None:
    """按运行时键取声明（兼容旧值 deep）"""
    key = normalize_runtime_key(raw)
    return RUNTIME_REGISTRY.get(key) if key else None


def list_runtimes() -> list[RuntimeSpec]:
    """全部内置运行时（顺序稳定, 供接口与前端选择器）"""
    return list(RUNTIME_REGISTRY.values())


def runtime_keys() -> list[str]:
    """全部运行时键"""
    return list(RUNTIME_REGISTRY.keys())


def legacy_exec_mode(raw: str | None) -> str:
    """运行时键 → 旧执行模式投影（未知值原样返回, 空值为空串）"""
    spec = get_runtime(raw)
    return spec.legacy_exec_mode if spec else (str(raw or "").strip().lower())


def merge_runtime_config(spec: RuntimeSpec, override: dict | None):
    """运行时默认预算 ← Agent `chat_modes` 覆盖（非法项忽略, 不抛异常）

    :param spec: 命中的运行时
    :param override: Agent 侧覆盖项（chat_modes[runtime_key] 或旧键 deep）
    :return: ChatModeConfig
    """
    from module_agent.agents.builtin import ChatModeConfig

    base = spec.budget()
    if isinstance(override, dict):
        for field_name in base:
            if field_name in override and override[field_name] is not None:
                base[field_name] = override[field_name]
    try:
        return ChatModeConfig(**base)
    except Exception:  # 覆盖项非法: 回退纯运行时默认
        return ChatModeConfig(**spec.budget())
