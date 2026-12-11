"""运行时层（Runtime）对外门面

运行时层是动态 Agent（ai_agent / hybrid）独有的**思维流程与执行逻辑内核**:
同一个 Agent / Skill 切换运行时, 执行流程与最终效果完全不同（04 设计 §2.3）。

对外只暴露四类符号:
- 声明与枚举: `RuntimeKey` / `RuntimeKernel` / `RuntimeSpec`
- 注册表: `RUNTIME_REGISTRY` / `get_runtime` / `list_runtimes`
- 解析: `resolve_runtime`（纯函数）
- 兼容: `normalize_runtime_key` / `legacy_exec_mode`（旧 fast/thinking/deep 归一化）
"""

from module_agent.runtimes.base import (
    RuntimeDecision,
    RuntimeKernel,
    RuntimeKey,
    RuntimeSpec,
)
from module_agent.runtimes.policy import resolve_runtime
from module_agent.runtimes.registry import (
    RUNTIME_REGISTRY,
    get_runtime,
    legacy_exec_mode,
    list_runtimes,
    merge_runtime_config,
    normalize_runtime_key,
    runtime_keys,
)

__all__ = [
    "RUNTIME_REGISTRY",
    "RuntimeDecision",
    "RuntimeKernel",
    "RuntimeKey",
    "RuntimeSpec",
    "get_runtime",
    "legacy_exec_mode",
    "list_runtimes",
    "merge_runtime_config",
    "normalize_runtime_key",
    "resolve_runtime",
    "runtime_keys",
]
