"""e2b 后端: E2B 云沙箱(隔离 microVM, 每会话一个实例, 结束即销毁)

- 依赖: `uv pip install e2b`(可选依赖, 不进主锁) + 通用配置「脚本沙箱」填 api_key
- 契约: 与 local 完全一致(文件投放/读取/列举 + 脚本或命令执行), 由 manager 在远端不可用时
  显式回退 local
- SDK 版本: e2b Python SDK v2(`AsyncSandbox`), 见 FEAT-SANDBOX-001 定案 W-28
- 模板: 官方 `code-interpreter-v1`(python3.13 + openpyxl/pandas/opencv 等常用库 + node/npm + zip/unzip);
  旧名 `code-interpreter` 在当前 E2B 基础设施下已 404
- 技能包 node 依赖(pptxgenjs/docx, 同 temp_source/package.json 版本): 会话打开时在工作区外
  一次性 npm install, 执行时经 NODE_PATH 注入; 安装失败只告警, python/bash 仍可用
- 超时: 所有远端调用统一 wait_for 包裹, 含创建/上传/执行; 会话销毁在 close()
"""

import asyncio
import importlib.util
import logging
import os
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

logger = logging.getLogger(__name__)

_ENTRY_FILES = {"python": "_codebiu_entry.py", "bash": "_codebiu_entry.sh", "node": "_codebiu_entry.js"}
_INPUT_FILE = "_codebiu_input.json"
_INTERPRETERS = {"python": "python3", "bash": "bash", "node": "node"}
_WORKSPACE = "/tmp/codebiu_ws"
_CALL_MARGIN_S = 30  # 单次 SDK 调用的额外等待余量
#: 技能包 node 依赖安装目录(工作区外, 不进产物清单与文件列表)
_NODE_HOME = "/tmp/codebiu_node"
#: 与 temp_source/package.json 同版本(local 后端经 NODE_PATH 指向预装目录解析同一组包)
_NODE_PACKAGES = ("pptxgenjs@4.0.1", "docx@9.16.2")


class E2BBackend(SandboxBackend):
    key = "e2b"
    name = "E2B 云沙箱"
    languages = frozenset(_ENTRY_FILES)
    supports_files = True

    def __init__(
        self, *, api_key: str = "", domain: str = "", template: str = "code-interpreter-v1", live_timeout_s: int = 600
    ) -> None:
        self._api_key = (api_key or "").strip() or os.environ.get("E2B_API_KEY", "").strip()
        self._domain = (domain or "").strip()
        self._template = (template or "").strip() or "code-interpreter-v1"
        self._live_timeout_s = max(int(live_timeout_s), 60)
        self._sbx = None
        self._node_path: str | None = None  # npm install 成功后的 node_modules 目录

    # ############################## 生命周期 ##############################
    def available(self) -> tuple[bool, str]:
        if importlib.util.find_spec("e2b") is None:
            return False, "未安装 e2b SDK(uv pip install e2b)"
        if not self._api_key:
            return False, "未配置 E2B API Key(通用配置→脚本沙箱 或 E2B_API_KEY)"
        return True, f"隔离 microVM, 模板 {self._template}, 存活 {self._live_timeout_s}s"

    async def open(self) -> None:
        ok, reason = self.available()
        if not ok:
            raise SandboxError(f"E2B 沙箱不可用: {reason}")
        from e2b import AsyncSandbox

        kwargs: dict = {"api_key": self._api_key, "timeout": self._live_timeout_s}
        if self._domain:
            kwargs["domain"] = self._domain
        try:
            self._sbx = await asyncio.wait_for(
                AsyncSandbox.create(self._template, **kwargs),
                timeout=self._live_timeout_s,
            )
        except asyncio.TimeoutError as e:
            raise SandboxError(f"E2B 沙箱创建超时(>{self._live_timeout_s}s)") from e
        except Exception as e:  # noqa: BLE001 - SDK 网络/凭据/模板异常统一归沙箱不可用
            raise SandboxError(f"E2B 沙箱创建失败: {type(e).__name__}: {e}") from e
        await self._call("mkdir", self._sbx.commands.run(f"mkdir -p {_WORKSPACE}"))
        await self._prepare_node_modules()

    async def _prepare_node_modules(self) -> None:
        """技能包 node 依赖(pptxgenjs/docx)装到工作区外, 执行时经 NODE_PATH 供 node 脚本解析

        与 local 后端的 temp_source/node_modules 对齐同一组包版本; 自定义模板已预装时按目录存在跳过。
        安装失败只告警(python/bash 不受影响), node 技能脚本执行时会以 "Cannot find module" 显式失败。
        """
        first = _NODE_PACKAGES[0].split("@", 1)[0]
        command = (
            f"command -v npm >/dev/null 2>&1 || exit 3; "
            f"[ -d {_NODE_HOME}/node_modules/{first} ] && exit 0; "
            f"mkdir -p {_NODE_HOME} && cd {_NODE_HOME} && "
            f"npm install --no-audit --no-fund --no-package-lock --loglevel=error {' '.join(_NODE_PACKAGES)}"
        )
        try:
            # SDK 对非零退出码抛 CommandExitException(含 stderr), 由 _call 统一转 SandboxError
            await self._call("安装技能包 node 依赖", self._sbx.commands.run(command, timeout=int(self._live_timeout_s)))
        except SandboxError as e:  # npm 缺失 / 安装失败: 只影响 node 技能脚本, 不阻断沙箱
            logger.warning("E2B 技能包 node 依赖安装失败(模板 %s): %s", self._template, e)
            return
        self._node_path = f"{_NODE_HOME}/node_modules"

    def _envs(self) -> dict[str, str] | None:
        return {"NODE_PATH": self._node_path} if self._node_path else None

    async def close(self) -> None:
        sbx, self._sbx = self._sbx, None
        if sbx is None:
            return
        try:
            await asyncio.wait_for(asyncio.shield(sbx.kill()), timeout=_CALL_MARGIN_S)
        except Exception:  # noqa: BLE001 - 销毁失败由 E2B 平台按存活超时回收
            pass

    def _require(self):
        if self._sbx is None:
            raise SandboxError("E2B 沙箱会话未打开")
        return self._sbx

    async def _call(self, action: str, awaitable, timeout_s: float | None = None):
        try:
            return await asyncio.wait_for(awaitable, timeout=timeout_s or self._live_timeout_s)
        except asyncio.TimeoutError as e:
            raise SandboxError(f"E2B {action} 超时(>{timeout_s or self._live_timeout_s}s)") from e
        except SandboxError:
            raise
        except Exception as e:  # noqa: BLE001 - SDK 异常统一归沙箱失败
            raise SandboxError(f"E2B {action} 失败: {type(e).__name__}: {e}") from e

    # ############################## 文件 ##############################
    async def put_files(self, files: dict[str, bytes]) -> list[str]:
        sbx = self._require()
        dirs = set()
        paths = []
        for rel, content in files.items():
            safe = safe_relpath(rel, allow_reserved=True)  # 内部写入口脚本/stdin; 调用方文件已在会话层校验
            parent = os.path.dirname(safe)
            if parent:
                dirs.add(parent)
            await self._call(f"上传 {safe}", sbx.files.write(f"{_WORKSPACE}/{safe}", to_bytes(content)))
            paths.append(safe)
        for directory in sorted(dirs):
            await self._call("建目录", sbx.commands.run(f"mkdir -p {_WORKSPACE}/{directory}"))
        return paths

    async def read_file(self, path: str) -> bytes:
        sbx = self._require()
        safe = safe_relpath(path)
        # SDK v2 默认 format="text"(二进制经 UTF-8 解码即损坏), 产物回读/下载必须按字节读
        data = await self._call(f"读取 {safe}", sbx.files.read(f"{_WORKSPACE}/{safe}", format="bytes"))
        return bytes(data)

    async def list_files(self) -> list[FileInfo]:
        sbx = self._require()
        result = await self._call(
            "列目录",
            sbx.commands.run(f"find {_WORKSPACE} -type f -printf '%s %p\\n' 2>/dev/null"),
        )
        infos: list[FileInfo] = []
        for line in (getattr(result, "stdout", "") or "").splitlines():
            size, _, path = line.partition(" ")
            if not path.startswith(_WORKSPACE + "/"):
                continue
            rel = path[len(_WORKSPACE) + 1:]
            if any(part.startswith(RESERVED_PREFIX) for part in rel.split("/")):
                continue
            infos.append(FileInfo(path=rel, size=int(size) if size.isdigit() else 0))
        return sorted(infos, key=lambda item: item.path)

    # ############################## 执行 ##############################
    async def run(self, request: ExecRequest) -> ExecResult:
        unsupported = self.supports(request)
        if unsupported:
            raise SandboxError(unsupported)
        sbx = self._require()
        files: dict[str, bytes] = {k: to_bytes(v) for k, v in (request.files or {}).items()}
        if request.command is None:
            if not (request.code or "").strip():
                raise SandboxError("脚本内容为空")
            files[_ENTRY_FILES[request.language]] = (request.code or "").encode("utf-8")
        if request.stdin is not None:
            files[_INPUT_FILE] = request.stdin.encode("utf-8")
        if files:
            await self.put_files(files)

        if request.command:
            command = request.command
        else:
            entry = _ENTRY_FILES[request.language]
            command = f"{_INTERPRETERS[request.language]} {entry}"
            if request.stdin is not None:
                command += f" < {_INPUT_FILE}"
        started = monotonic()
        result = await self._call(
            "执行",
            sbx.commands.run(
                f"cd {_WORKSPACE} && {command}", timeout=int(request.timeout_s), envs=self._envs()
            ),
            timeout_s=request.timeout_s + _CALL_MARGIN_S,
        )
        stdout = str(getattr(result, "stdout", "") or "")
        stderr = str(getattr(result, "stderr", "") or "")
        truncated = len(stdout.encode()) + len(stderr.encode()) > request.max_output_bytes
        if truncated:
            stdout, stderr = stdout[: request.max_output_bytes], stderr[: request.max_output_bytes]
        exit_code = int(getattr(result, "exit_code", 0) or 0)
        if exit_code != 0:
            raise SandboxError(
                f"脚本退出码 {exit_code}: {(stderr.strip() or stdout.strip())[:500]}"
            )
        return ExecResult(
            stdout=stdout,
            stderr=stderr,
            exit_code=exit_code,
            duration_ms=int((monotonic() - started) * 1000),
            truncated=truncated,
        )
