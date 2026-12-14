"""local 后端: 本地一次性工作区 + 子进程(零依赖兜底, 全程异步)

不阻塞事件循环的四条保证:
1. 子进程 stdin/stdout/stderr 全部由**文件**承载(不占管道缓冲区, 不会 write 阻塞);
2. 等待退出用 `asyncio.wait_for(proc.wait(), 0.1)` 轮询, 同一循环里检查超时与输出体积,
   超限/超时立即 SIGKILL 整个**进程组**(start_new_session), 孙进程一并回收;
3. 任务被取消(CancelledError)时同样杀进程组并回收, 绝不留孤儿进程;
4. 文件落盘/读取/目录遍历走 `asyncio.to_thread`, 并发受模块级信号量约束。

隔离边界: 独立进程 + 环境变量按白名单构建(PATH 与宿主工具一致以便 node/unzip 等技能依赖可用,
其余变量清空) + 一次性临时目录 + HOME/TMPDIR 指向工作区; 进程身份仍为宿主用户,
强隔离(CPU/内存/网络配额)依赖部署层容器化。
"""

import asyncio
import os
import signal
import sys
import tempfile
from contextlib import suppress
from pathlib import Path
from time import monotonic

from module_sandbox.service.base import (
    RESERVED_PREFIX,
    ExecRequest,
    ExecResult,
    FileInfo,
    SandboxBackend,
    SandboxError,
    safe_relpath,
    to_bytes,
)

_ENTRY_FILES = {"python": "_codebiu_entry.py", "bash": "_codebiu_entry.sh", "node": "_codebiu_entry.js"}
_INPUT_FILE = "_codebiu_input.json"
_INTERPRETERS = {
    # -s 隔离用户级 site、-E 忽略 PYTHON* 环境注入; 入口脚本置于工作区根 → 同级模块可直接 import
    "python": [sys.executable, "-s", "-E"],
    "bash": ["bash", "--noprofile", "--norc"],
    "node": ["node"],
}
_BASE_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
_POLL_S = 0.1  # 退出/超时/体积巡检间隔(短脚本由 wait 立即返回, 无额外延迟)
_KILL_GRACE_S = 5.0

#: 平台预置 node 模块目录(社区技能包依赖如 pptxgenjs 预装于此, 经 NODE_PATH 解析)
_NODE_MODULE_DIRS = (
    Path(__file__).resolve().parents[3] / "temp_source" / "node_modules",
    Path(__file__).resolve().parents[3] / "node_modules",
)


def _child_path() -> str:
    """子进程 PATH: 当前解释器目录 + 宿主 PATH + 系统基础目录(与 _which 判定保持一致)

    与宿主的可用工具保持一致(node/npm/unzip 等技能包依赖), 避免「探测可用但执行找不到」。
    """
    seen: set[str] = set()
    parts: list[str] = []
    for entry in (
        str(Path(sys.executable).parent),
        *os.environ.get("PATH", "").split(os.pathsep),
        *_BASE_PATH.split(os.pathsep),
    ):
        if entry and entry not in seen:
            seen.add(entry)
            parts.append(entry)
    return os.pathsep.join(parts)


def _node_path() -> str:
    """NODE_PATH: 宿主显式声明 + 平台预置 node_modules(仅列已存在的目录)"""
    seen: set[str] = set()
    parts: list[str] = []
    candidates = [p for p in os.environ.get("NODE_PATH", "").split(os.pathsep) if p]
    candidates.extend(str(p) for p in _NODE_MODULE_DIRS if p.is_dir())
    for entry in candidates:
        if entry not in seen:
            seen.add(entry)
            parts.append(entry)
    return os.pathsep.join(parts)

#: 模块级并发闸门(所有会话共享; manager 按 sandbox.max_concurrency 调整)
_semaphore = asyncio.Semaphore(2)
_semaphore_size = 2


def configure(max_concurrency: int) -> None:
    """调整本地执行并发上限(配置变更时调用; 仅在空载时替换, 避免打断在跑任务)"""
    global _semaphore, _semaphore_size
    max_concurrency = max(1, int(max_concurrency))
    if max_concurrency != _semaphore_size:
        _semaphore = asyncio.Semaphore(max_concurrency)
        _semaphore_size = max_concurrency


class LocalBackend(SandboxBackend):
    key = "local"
    name = "本地临时目录"
    languages = frozenset(_ENTRY_FILES)
    supports_files = True

    def __init__(self, workspace: Path) -> None:
        self._ws = Path(workspace)

    # ############################## 生命周期 ##############################
    def available(self) -> tuple[bool, str]:
        extra = [lang for lang in ("bash", "node") if self._which(lang)]
        langs = "python" + (f"/{'/'.join(extra)}" if extra else "")
        return True, f"子进程隔离(并发 {_semaphore_size}), 解释器就绪: {langs}"

    def supports(self, request: ExecRequest) -> str | None:
        unsupported = super().supports(request)
        if unsupported:
            return unsupported
        if request.command:
            return None if self._which("bash") else "宿主未安装 bash"
        return None if self._which(request.language) else f"宿主未安装 {request.language} 解释器"

    async def open(self) -> None:
        await asyncio.to_thread(self._ws.mkdir, parents=True, exist_ok=True)

    async def close(self) -> None:
        import shutil

        await asyncio.to_thread(shutil.rmtree, self._ws, True)

    def _which(self, language: str) -> bool:
        from shutil import which

        return which(_INTERPRETERS[language][0]) is not None

    # ############################## 文件 ##############################
    def _resolve(self, rel: str, *, allow_reserved: bool = False) -> Path:
        safe = safe_relpath(rel, allow_reserved=allow_reserved)
        root = self._ws.resolve()
        target = (root / safe).resolve()
        try:
            target.relative_to(root)
        except ValueError:
            raise SandboxError(f"工作区路径越界: {rel}")
        return target

    async def put_files(self, files: dict[str, bytes]) -> list[str]:
        def _write() -> list[str]:
            self._ws.mkdir(parents=True, exist_ok=True)
            paths = []
            for rel, content in files.items():
                # allow_reserved: 内部写入口脚本/stdin/日志; 调用方文件的外部校验见 session.put_files
                target = self._resolve(rel, allow_reserved=True)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(to_bytes(content))
                paths.append(str(Path(safe_relpath(rel, allow_reserved=True))))
            return paths

        return await asyncio.to_thread(_write)

    async def read_file(self, path: str) -> bytes:
        return await asyncio.to_thread(self._resolve(path).read_bytes)

    async def list_files(self) -> list[FileInfo]:
        def _walk() -> list[FileInfo]:
            if not self._ws.exists():
                return []
            infos = []
            for path in sorted(self._ws.rglob("*")):
                rel = path.relative_to(self._ws)
                if any(part.startswith(RESERVED_PREFIX) for part in rel.parts):
                    continue  # 内部控制文件不计入工作区
                if path.is_file():
                    infos.append(FileInfo(path=str(rel), size=path.stat().st_size))
            return infos

        return await asyncio.to_thread(_walk)

    # ############################## 执行 ##############################
    async def run(self, request: ExecRequest) -> ExecResult:
        unsupported = self.supports(request)
        if unsupported:
            raise SandboxError(unsupported)
        started = monotonic()
        async with _semaphore:
            await self._materialize(request)
            argv = self._argv(request)
            return await self._spawn(argv, request, started)

    async def _materialize(self, request: ExecRequest) -> None:
        files: dict[str, bytes] = {k: to_bytes(v) for k, v in (request.files or {}).items()}
        if request.command is None:
            code = request.code or ""
            if not code.strip():
                raise SandboxError("脚本内容为空")
            files[_ENTRY_FILES[request.language]] = code.encode("utf-8")
        if request.stdin is not None:
            files[_INPUT_FILE] = request.stdin.encode("utf-8")
        await self.put_files(files)

    def _argv(self, request: ExecRequest) -> list[str]:
        if request.command:
            return [*_INTERPRETERS["bash"], "-c", request.command]
        return [*_INTERPRETERS[request.language], _ENTRY_FILES[request.language]]

    def _env(self, request: ExecRequest) -> dict[str, str]:
        ws = str(self._ws)
        env = {
            "PATH": _child_path(),  # 与宿主工具一致(node/npm/unzip 等被技能脚本使用)
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "TZ": "Asia/Shanghai",
            "HOME": ws,  # 防止写用户主目录
            "TMPDIR": ws,
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        node_path = _node_path()  # 预置 node_modules: pptxgenjs 等技能包依赖
        if node_path:
            env["NODE_PATH"] = node_path
        for name in request.env_allowed or ():
            value = os.environ.get(name)
            if value is not None:
                env[name] = value  # 仅显式声明的变量放行
        return env

    async def _spawn(self, argv: list[str], request: ExecRequest, started: float) -> ExecResult:
        stdin_path = self._ws / _INPUT_FILE
        stdin_f = open(stdin_path, "rb") if stdin_path.exists() else open(os.devnull, "rb")
        stdout_f = open(self._ws / "_codebiu_stdout.log", "wb+")
        stderr_f = open(self._ws / "_codebiu_stderr.log", "wb+")
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv,
                cwd=str(self._ws),
                env=self._env(request),
                stdin=stdin_f,
                stdout=stdout_f,
                stderr=stderr_f,
                start_new_session=True,  # 独立进程组: 超时/取消可整组回收
            )
        except FileNotFoundError as e:
            raise SandboxError(f"沙箱解释器不可用: {e}") from e
        finally:
            # 子进程已继承文件描述符, 父进程句柄可立即关闭(不占管道/不阻塞)
            for handle in (stdin_f, stdout_f, stderr_f):
                handle.close()

        reason = await self._wait(proc, request)
        elapsed_ms = int((monotonic() - started) * 1000)
        if reason:
            raise SandboxError(reason)

        limit = request.max_output_bytes
        out_path, err_path = self._ws / "_codebiu_stdout.log", self._ws / "_codebiu_stderr.log"
        out_total = out_path.stat().st_size + err_path.stat().st_size
        stdout = await asyncio.to_thread(self._read_capped, out_path, limit)
        stderr = await asyncio.to_thread(self._read_capped, err_path, limit)
        if proc.returncode != 0:
            raise SandboxError(
                f"脚本退出码 {proc.returncode}: "
                f"{(stderr.strip() or stdout.strip())[:500]}"
            )
        return ExecResult(
            stdout=stdout,
            stderr=stderr,
            exit_code=int(proc.returncode),
            duration_ms=elapsed_ms,
            truncated=out_total > limit,
        )

    async def _wait(self, proc: asyncio.subprocess.Process, request: ExecRequest) -> str | None:
        """等待退出: 超时/输出超限立即杀进程组; 任务取消同样杀组并回收"""
        out_path, err_path = self._ws / "_codebiu_stdout.log", self._ws / "_codebiu_stderr.log"
        loop = asyncio.get_running_loop()
        deadline = loop.time() + request.timeout_s
        try:
            while proc.returncode is None:
                remaining = deadline - loop.time()
                if remaining <= 0:
                    await self._kill(proc)
                    return f"脚本执行超时(>{request.timeout_s:.0f}s), 已终止"
                try:
                    await asyncio.wait_for(proc.wait(), timeout=min(remaining, _POLL_S))
                except asyncio.TimeoutError:
                    pass
                if proc.returncode is None and (
                    out_path.stat().st_size + err_path.stat().st_size > request.max_output_bytes
                ):
                    await self._kill(proc)
                    return f"脚本输出超限(>{request.max_output_bytes // 1024}KB), 已终止"
        except asyncio.CancelledError:
            await self._kill(proc)
            raise
        if proc.returncode is None:  # 兜底: 循环退出但进程未回收
            await self._kill(proc)
        return None

    async def _kill(self, proc: asyncio.subprocess.Process) -> None:
        """SIGKILL 整个进程组并回收(取消/超时/超限共用, 确保不留孤儿)

        任务已取消时 await 会立即再抛 CancelledError: 信号已发出, 回收交给后台等待任务完成,
        调用方因此能立即返回而不被卡住。
        """
        with suppress(ProcessLookupError, PermissionError):
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        with suppress(ProcessLookupError):
            proc.kill()
        reaper = asyncio.ensure_future(proc.wait())
        try:
            await asyncio.wait_for(asyncio.shield(reaper), timeout=_KILL_GRACE_S)
        except asyncio.CancelledError:
            raise
        except (asyncio.TimeoutError, ProcessLookupError):
            reaper.cancel()

    @staticmethod
    def _read_capped(path: Path, limit: int) -> str:
        with open(path, "rb") as f:
            return f.read(limit + 1)[:limit].decode("utf-8", errors="replace")

    # ############################## 临时目录工具 ##############################
    @staticmethod
    def new_workspace(prefix: str = "codebiu_sbx_") -> Path:
        return Path(tempfile.mkdtemp(prefix=prefix))
