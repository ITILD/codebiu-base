"""沙箱管理器(FEAT-SANDBOX-001): 配置 → 后端路由 → 会话注册表 → 回收

对外三种形态(AI 只是其中一个消费者):
- `oneshot_result(request)`   一次性执行: 临时工作区, 返回结果 + 变更文件
- `open_session/get_session`  会话执行: 工作区跨多次调用复用(同一对话/任务的多步脚本续跑)
- `run_shell(session_id, cmd)` 命令执行: 对齐 LangGraph/DeepAgents execute 语义

后端选择与降级必须显式: 目标后端 = 通用配置 `sandbox.backend`(e2b / local);
e2b 不可用(缺依赖/密钥)时按 fallback_to_local 回退本地, 并在会话 info / 结果 meta / 启动日志标注,
关闭回退则直接报错。
"""

import asyncio
import logging
import os
import shutil
import tempfile
import time
import uuid
from collections import OrderedDict
from pathlib import Path

from module_sandbox.service import local as local_backend
from module_sandbox.service.base import (
    ExecRequest,
    ExecResult,
    SandboxBackend,
    SandboxError,
    parse_stdout,
)
from module_sandbox.service.e2b import E2BBackend
from module_sandbox.service.local import LocalBackend
from module_sandbox.service.session import SandboxSession

logger = logging.getLogger(__name__)

MAX_CODE_BYTES = 512 * 1024
_SETTINGS_TTL_S = 10.0


def _workspace_root() -> Path:
    """进程级工作区根: /tmp/codebiu_sandbox/pid_<pid>

    按进程隔离(多 worker / 多实例共用 /tmp 时互不清理对方工作区);
    进程退出后残留目录由下次启动按「pid 是否存活」判定清理。
    """
    root = Path(tempfile.gettempdir()) / "codebiu_sandbox" / f"pid_{os.getpid()}"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, ValueError):
        return False
    except PermissionError:
        return True
    return True


class SandboxManager:
    """进程级单例: 会话注册表 + 配置缓存 + 后端路由"""

    def __init__(self) -> None:
        self._sessions: OrderedDict[str, SandboxSession] = OrderedDict()
        self._lock = asyncio.Lock()
        self._settings = None
        self._settings_at = 0.0
        self._override = None  # 测试/诊断用配置覆盖

    # ############################## 配置 ##############################
    def override_settings(self, settings) -> None:
        """覆盖配置来源(None 恢复读取通用配置); 仅测试与诊断使用"""
        self._override = settings

    async def settings(self):
        from common.config.dynamic.schemas import SandboxSettings

        if self._override is not None:
            local_backend.configure(self._override.max_concurrency)
            return self._override
        now = time.monotonic()
        if self._settings is not None and now - self._settings_at <= _SETTINGS_TTL_S:
            return self._settings
        try:
            from common.config.dynamic import get_settings

            self._settings = await get_settings(SandboxSettings)
        except Exception as e:  # noqa: BLE001 - DB 未就绪/测试环境: 用默认值(回退链仍可运行)
            logger.debug("沙箱配置读取失败, 使用默认值: %s", e)
            self._settings = SandboxSettings()
        self._settings_at = now
        local_backend.configure(self._settings.max_concurrency)
        return self._settings

    async def _backend_probe(self, key: str, settings) -> tuple[bool, str]:
        """后端可用性(不创建真实会话; local 用一个临时目录实例探测)"""
        if key == "e2b":
            return E2BBackend(
                api_key=settings.e2b.api_key,
                domain=settings.e2b.domain,
                template=settings.e2b.template,
                live_timeout_s=settings.e2b.timeout_s,
            ).available()
        return LocalBackend(_workspace_root()).available()

    # ############################## 状态 / 探测 ##############################
    async def status(self) -> dict:
        settings = await self.settings()
        backends = {}
        for key in ("e2b", "local"):
            ok, detail = await self._backend_probe(key, settings)
            backends[key] = {
                "name": "E2B 云沙箱" if key == "e2b" else "本地临时目录",
                "available": ok,
                "detail": detail,
                "languages": sorted(["python", "bash", "node"]),
                "supports_files": True,
            }
        configured = settings.backend
        active = configured if backends[configured]["available"] else ""
        if not active and settings.fallback_to_local:
            active = "local" if backends["local"]["available"] else ""
        return {
            "configured_backend": configured,
            "active_backend": active,
            "fallback": bool(active) and active != configured,
            "fallback_to_local": settings.fallback_to_local,
            "timeout_s": settings.timeout_s,
            "max_output_kb": settings.max_output_kb,
            "max_concurrency": settings.max_concurrency,
            "session_ttl_s": settings.session_ttl_s,
            "max_sessions": settings.max_sessions,
            "max_workspace_mb": settings.max_workspace_mb,
            "backends": backends,
            "sessions": {"open": len(self._sessions), "max": settings.max_sessions},
        }

    async def ready(self) -> bool:
        """有生效后端(供 ToolGate 沙箱特性与运行时解析使用)"""
        return bool((await self.status())["active_backend"])

    async def probe(self) -> dict:
        """最简脚本端到端探测(不抛错, 结果以 ok 字段表达)"""
        started = time.monotonic()
        try:
            out = await self.oneshot_result(
                ExecRequest(language="python", code="print('{\"ok\": true}')", timeout_s=60)
            )
        except SandboxError as e:
            return {
                "ok": False,
                "backend": "",
                "error": str(e),
                "elapsed_ms": int((time.monotonic() - started) * 1000),
            }
        parsed = parse_stdout(out["stdout"])
        return {
            "ok": parsed.get("ok") is True,
            "backend": out["meta"]["sandbox"]["backend"],
            "fallback_from": out["meta"]["sandbox"].get("fallback_from"),
            "elapsed_ms": int((time.monotonic() - started) * 1000),
        }

    # ############################## 会话 ##############################
    async def _create_backend(self, settings, ttl_s: int) -> tuple[SandboxBackend, str | None]:
        configured = settings.backend
        if configured == "e2b":
            backend = E2BBackend(
                api_key=settings.e2b.api_key,
                domain=settings.e2b.domain,
                template=settings.e2b.template,
                live_timeout_s=max(ttl_s, settings.e2b.timeout_s),
            )
            ok, reason = backend.available()
            if ok:
                return backend, None
            cause = f"E2B 云沙箱不可用({reason})"
            if not settings.fallback_to_local:
                raise SandboxError(f"沙箱后端不可用: {cause}")
            logger.debug("沙箱后端回退: e2b → local(%s)", cause)
            return LocalBackend(_new_workspace_path()), cause
        return LocalBackend(_new_workspace_path()), None

    async def open_session(
        self, session_id: str | None = None, *, ttl_s: int | None = None, backend: str | None = None
    ) -> SandboxSession:
        """打开或复用会话: 同一 session_id 复用工作区并续期(多步脚本续跑)"""
        settings = await self.settings()
        async with self._lock:
            if session_id and session_id in self._sessions:
                session = self._sessions[session_id]
                if not session.expired():
                    session.ttl_s = ttl_s or session.ttl_s
                    session.last_used_at = time.time()
                    self._sessions.move_to_end(session_id)
                    return session
                await self._drop_locked(session_id)
            await self._evict_locked(settings.max_sessions)
            sid = session_id or f"sbx_{uuid.uuid4().hex[:16]}"
            if backend and backend not in ("e2b", "local"):
                raise SandboxError(f"未知沙箱后端: {backend!r}(可选: e2b / local)")
            if backend and backend != settings.backend:
                settings = settings.model_copy(update={"backend": backend})
            session_backend, fallback_from = await self._create_backend(
                settings, ttl_s or settings.session_ttl_s
            )
            session = SandboxSession(
                sid,
                session_backend,
                ttl_s=ttl_s or settings.session_ttl_s,
                fallback_from=fallback_from,
                max_workspace_bytes=settings.max_workspace_mb * 1024 * 1024,
            )
            try:
                await session.initialize()
            except Exception:
                await session.close()
                raise
            self._sessions[sid] = session
            return session

    async def get_session(self, session_id: str) -> SandboxSession:
        async with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                raise SandboxError(f"沙箱会话不存在或已回收: {session_id}")
            if session.expired():
                await self._drop_locked(session_id)
                raise SandboxError(f"沙箱会话闲置超时已回收: {session_id}")
            session.last_used_at = time.time()
            self._sessions.move_to_end(session_id)
            return session

    async def close_session(self, session_id: str) -> bool:
        async with self._lock:
            return await self._drop_locked(session_id)

    async def list_sessions(self) -> list[dict]:
        async with self._lock:
            return [session.info() for session in self._sessions.values()]

    async def reap(self) -> int:
        """回收闲置会话(启动钩子周期调用)"""
        async with self._lock:
            expired = [sid for sid, session in self._sessions.items() if session.expired()]
            for sid in expired:
                await self._drop_locked(sid)
            return len(expired)

    async def _evict_locked(self, max_sessions: int) -> None:
        while len(self._sessions) >= max_sessions:
            oldest = next(iter(self._sessions))
            await self._drop_locked(oldest)

    async def _drop_locked(self, session_id: str) -> bool:
        session = self._sessions.pop(session_id, None)
        if session is None:
            return False
        try:
            await session.close()
        except Exception as e:  # noqa: BLE001 - 回收失败不阻塞新会话
            logger.warning("沙箱会话回收失败 %s: %s", session_id, e)
        return True

    # ############################## 执行 ##############################
    def _cap_request(self, request: ExecRequest, settings) -> ExecRequest:
        if request.code and len(request.code.encode()) > MAX_CODE_BYTES:
            raise SandboxError(f"脚本过大(>{MAX_CODE_BYTES // 1024}KB)")
        return ExecRequest(
            language=request.language,
            code=request.code,
            command=request.command,
            stdin=request.stdin,
            files=dict(request.files or {}),
            env_allowed=tuple(request.env_allowed or ()),
            timeout_s=min(float(request.timeout_s or settings.timeout_s), settings.timeout_s),
            max_output_bytes=min(request.max_output_bytes, settings.max_output_kb * 1024),
        )

    async def oneshot_result(self, request: ExecRequest, *, backend: str | None = None) -> dict:
        """一次性执行: 临时会话 → 执行 → 回读变更文件 → 销毁"""
        settings = await self.settings()
        request = self._cap_request(request, settings)
        session = await self.open_session(ttl_s=60, backend=backend)
        try:
            if request.files:
                await session.put_files(request.files)
            result, changes = await session.exec(request)
            files = await session.read_changed_text(changes)
        finally:
            await self.close_session(session.session_id)
        return {
            **result.as_dict(),
            "files": files,
            "changes": {k: changes[k] for k in ("added", "modified", "deleted")},
            "meta": {
                "sandbox": {
                    "backend": session.backend.key,
                    "fallback_from": session.fallback_from,
                    "oneshot": True,
                    "workspace_bytes": changes["workspace_bytes"],
                }
            },
        }

    async def exec_in_session(self, session_id: str, request: ExecRequest) -> dict:
        """会话内执行(严格: 会话必须存在, 供 /sandbox API 使用)"""
        settings = await self.settings()
        request = self._cap_request(request, settings)
        session = await self.get_session(session_id)
        return await self._exec_and_collect(session, request)

    async def _exec_and_collect(self, session: SandboxSession, request: ExecRequest) -> dict:
        if request.files:
            await session.put_files(request.files)
        result, changes = await session.exec(request)
        files = await session.read_changed_text(changes)
        return {
            **result.as_dict(),
            "files": files,
            "changes": {k: changes[k] for k in ("added", "modified", "deleted")},
            "meta": {
                "sandbox": {
                    "backend": session.backend.key,
                    "session_id": session.session_id,
                    "fallback_from": session.fallback_from,
                    "workspace_bytes": changes["workspace_bytes"],
                    "over_limit": changes["over_limit"],
                }
            },
        }

    async def run_script(
        self,
        *,
        code: str,
        language: str = "python",
        stdin: str | None = None,
        session_id: str | None = None,
        files: dict[str, str | bytes] | None = None,
        timeout_s: float | None = None,
        env_allowed: tuple[str, ...] = (),
        backend: str | None = None,
    ) -> dict:
        """脚本执行入口(AI 运行时 / 脚本类 Skill 共用)

        session_id 有值 → 会话执行(不存在则自动创建, 支持多步续跑); 空 → 一次性执行。
        """
        request = ExecRequest(
            language=language,
            code=code,
            stdin=stdin,
            files=files or {},
            env_allowed=env_allowed,
            timeout_s=timeout_s or 60,
        )
        if session_id:
            settings = await self.settings()
            request = self._cap_request(request, settings)
            session = await self.open_session(session_id)
            return await self._exec_and_collect(session, request)
        return await self.oneshot_result(request, backend=backend)

    async def run_shell(
        self, command: str, *, session_id: str | None = None, timeout_s: float | None = None
    ) -> dict:
        """命令执行(对齐 LangGraph/DeepAgents execute 语义): 作为其沙箱后端适配点"""
        request = ExecRequest(command=command, timeout_s=timeout_s or 60)
        if session_id:
            settings = await self.settings()
            request = self._cap_request(request, settings)
            session = await self.open_session(session_id)
            return await self._exec_and_collect(session, request)
        return await self.oneshot_result(request)

    # ############################## 生命周期 ##############################
    async def startup(self) -> dict:
        """启动钩子: 清理本进程残留 + 崩溃进程遗留工作区, 打印生效后端(回退必须显式可见)"""
        root = Path(tempfile.gettempdir()) / "codebiu_sandbox"
        own = _workspace_root()

        def _cleanup() -> int:
            count = 0
            if not root.exists():
                return 0
            for path in root.iterdir():
                if not path.is_dir():
                    continue
                if path.name.startswith("pid_"):
                    if path == own:
                        # 本进程 pid 目录: 仅可能是上次运行中断的残留
                        for child in path.iterdir():
                            shutil.rmtree(child, ignore_errors=True)
                            count += 1
                        continue
                    try:
                        pid = int(path.name[4:])
                    except ValueError:
                        continue
                    if not _pid_alive(pid):  # 已退出进程的遗留工作区
                        shutil.rmtree(path, ignore_errors=True)
                        count += 1
                elif path.name.startswith(("sbx_", "agent-", "oneshot_")):
                    shutil.rmtree(path, ignore_errors=True)  # 旧版布局(无进程隔离)
                    count += 1
            return count

        removed = await asyncio.to_thread(_cleanup)
        status = await self.status()
        if status["active_backend"]:
            detail = status["backends"][status["active_backend"]]["detail"]
            (logger.warning if status["fallback"] else logger.info)(
                "沙箱生效后端: %s%s(%s)%s",
                status["active_backend"],
                f" ← 配置后端 {status['configured_backend']} 不可用已回退" if status["fallback"] else "",
                detail,
                f"; 已清理残留工作区 {removed} 个" if removed else "",
            )
        else:
            logger.warning("沙箱无可用后端(配置 %s): 代码执行类能力将被跳过", status["configured_backend"])
        return status


def _new_workspace_path() -> Path:
    return _workspace_root() / f"sbx_{uuid.uuid4().hex[:16]}"


_manager: SandboxManager | None = None


def get_manager() -> SandboxManager:
    """进程级单例"""
    global _manager
    if _manager is None:
        _manager = SandboxManager()
    return _manager


async def reaper_loop(interval_s: int = 60) -> None:
    """后台回收协程(由模块启动钩子拉起; 进程退出即结束)"""
    while True:
        await asyncio.sleep(interval_s)
        try:
            await get_manager().reap()
        except Exception as e:  # noqa: BLE001 - 回收失败仅告警
            logger.warning("沙箱会话回收失败: %s", e)


__all__ = [
    "ExecRequest",
    "ExecResult",
    "SandboxError",
    "SandboxManager",
    "get_manager",
    "reaper_loop",
    "parse_stdout",
]
