"""沙箱能力层契约(FEAT-SANDBOX-001, module_sandbox)

沙箱的通用语义(与调用方无关, AI 只是其中一个消费者):
    交给沙箱 = 一组文件 + 一段脚本(或一条 shell 命令) + 可选 stdin
    拿回     = 执行结果(stdout/stderr/退出码) + 工作区变更文件

三种使用形态:
- 一次性(oneshot): 临时工作区执行一次即销毁 —— 脚本类 Skill、单次数据处理
- 会话(SandboxSession): 工作区跨多次执行复用, 后续执行可见前序产物 —— 同一对话/任务多步脚本
- 命令(command): 等价 LangGraph/DeepAgents `SandboxBackendProtocol.execute` 的 shell 语义

非阻塞约束(所有后端必须遵守):
- 全部 API 为 async, 不得在事件循环内做同步阻塞调用(文件 IO 走 to_thread);
- local 后端以文件承载 stdin/stdout(不占用管道缓冲区)、进程组硬杀(不留孤儿)、
  执行超时/输出超限/任务取消三条路径都必须杀进程并回收;
- 并发受通用配置 `sandbox.max_concurrency` 约束, 批量脚本不会拖垮异步服务。
"""

import hashlib
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path

#: 沙箱内部控制文件前缀(工作区用户文件禁用该前缀, 列目录/变更检测自动排除)
RESERVED_PREFIX = "_codebiu_"


class SandboxError(ValueError):
    """沙箱边界内的可预期失败(语言不支持/超时/输出超限/非零退出/后端不可用)"""


@dataclass(frozen=True)
class FileInfo:
    """工作区文件元信息(路径相对工作区根)"""

    path: str
    size: int


@dataclass(frozen=True)
class ExecRequest:
    """一次执行请求(与后端无关; 资源上限由 manager 按通用配置封顶)"""

    language: str = "python"  # python / bash / node
    code: str | None = None  # 脚本内容(code 与 command 二选一)
    command: str | None = None  # shell 命令(等价 LangGraph execute 语义)
    stdin: str | None = None  # 脚本/命令的标准输入(通常为 JSON 文本)
    files: dict[str, str | bytes] = field(default_factory=dict)  # 本次随附写入的文件
    env_allowed: tuple[str, ...] = ()  # 允许透传的宿主环境变量(local 生效)
    timeout_s: float = 60.0
    max_output_bytes: int = 1024 * 1024


@dataclass(frozen=True)
class ExecResult:
    """执行产物(已按上限截断)"""

    stdout: str
    stderr: str
    exit_code: int
    duration_ms: int
    truncated: bool = False

    def as_dict(self) -> dict:
        return {
            "stdout": self.stdout,
            "stderr": self.stderr,
            "exit_code": self.exit_code,
            "duration_ms": self.duration_ms,
            "truncated": self.truncated,
        }


def to_bytes(value: str | bytes) -> bytes:
    return value if isinstance(value, bytes) else str(value).encode("utf-8")


def fingerprint(data: bytes) -> str:
    """文件指纹: 小文件内容哈希, 大文件仅长度(避免每次执行读大量数据)"""
    if len(data) > 4 * 1024 * 1024:
        return f"size:{len(data)}"
    return f"{len(data)}:{hashlib.sha1(data).hexdigest()[:16]}"


def safe_relpath(path: str, *, allow_reserved: bool = False) -> str:
    """工作区相对路径校验(拒绝绝对路径与 .. 穿越; 默认拒绝保留前缀)

    allow_reserved=True 仅用于沙箱内部写控制文件(入口脚本/stdin/日志), 调用方投放的文件必须走默认校验。
    """
    rel = Path(str(path).replace("\\", "/"))
    if rel.is_absolute() or ".." in rel.parts or not rel.parts:
        raise SandboxError(f"工作区路径非法: {path}")
    if not allow_reserved and (
        rel.parts[0].startswith(RESERVED_PREFIX) or rel.name.startswith(RESERVED_PREFIX)
    ):
        raise SandboxError(f"路径使用保留前缀: {path}")
    return str(rel)


def parse_stdout(stdout: str) -> dict:
    """stdout 末行若为 JSON object 则作为结构化结果, 否则 {"text": stdout}"""
    lines = [line for line in stdout.strip().splitlines() if line.strip()]
    if lines:
        try:
            parsed = json.loads(lines[-1])
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, dict):
            return parsed
    return {"text": stdout.strip()}


class SandboxBackend(ABC):
    """会话级后端实例: 一个实例对应一个工作区(本地目录 / 云端沙箱)"""

    key: str = ""
    name: str = ""
    languages: frozenset[str] = frozenset({"python"})
    supports_files: bool = True

    def available(self) -> tuple[bool, str]:
        """后端是否可用(依赖/凭据), 返回 (ok, 就绪说明或不可用原因)"""
        return True, ""

    def supports(self, request: ExecRequest) -> str | None:
        """是否支持该请求: 支持返回 None, 否则返回不支持原因"""
        if request.command:
            return None
        if request.language not in self.languages:
            return f"不支持的语言 {request.language!r}(可选: {sorted(self.languages)})"
        return None

    @abstractmethod
    async def open(self) -> None: ...

    @abstractmethod
    async def close(self) -> None: ...

    @abstractmethod
    async def put_files(self, files: dict[str, bytes]) -> list[str]: ...

    @abstractmethod
    async def read_file(self, path: str) -> bytes: ...

    @abstractmethod
    async def list_files(self) -> list[FileInfo]: ...

    @abstractmethod
    async def run(self, request: ExecRequest) -> ExecResult: ...
