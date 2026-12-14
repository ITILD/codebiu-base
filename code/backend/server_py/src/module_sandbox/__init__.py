"""沙箱能力层出口(FEAT-SANDBOX-001)

- 契约与错误: SandboxError / ExecRequest / ExecResult / parse_stdout
- 会话与管理: get_manager()(进程级单例), reaper_loop()(闲置回收)
"""

from module_sandbox.service.base import (  # noqa: F401
    ExecRequest,
    ExecResult,
    FileInfo,
    SandboxError,
    parse_stdout,
)
from module_sandbox.service.manager import (  # noqa: F401
    SandboxManager,
    get_manager,
    reaper_loop,
)

__all__ = [
    "ExecRequest",
    "ExecResult",
    "FileInfo",
    "SandboxError",
    "SandboxManager",
    "get_manager",
    "parse_stdout",
    "reaper_loop",
]
