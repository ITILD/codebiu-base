"""沙箱会话(FEAT-SANDBOX-001): 工作区跨多次执行复用 + 变更文件追踪

设计取舍:
- **一次性需求**(脚本类 Skill、单次数据处理)用 manager.oneshot: 临时会话执行完即销毁;
- **长时间运行需求**(同一对话/任务的多步脚本)用会话: 同一工作区连续执行, 后续步骤可见前序
  产物(文件持久, 进程不持久——每次执行仍是独立进程, 与云端沙箱语义一致);
- 会话按 TTL 闲置回收, 进程内注册(session 不可跨进程/重启, 重启后工作区目录会被启动清理);
- 变更检测: 每次执行前后对比工作区文件指纹(小文件内容哈希/大文件长度), 返回新增/修改/删除;
  调用方据此拿回"改了哪些文件", 而无需关心后端是本地还是云端。
"""

import asyncio
import time

from module_sandbox.service.base import (
    ExecRequest,
    ExecResult,
    FileInfo,
    SandboxBackend,
    SandboxError,
    fingerprint,
    safe_relpath,
)


class SandboxSession:
    """一个工作区 = 一个会话(本地目录 / 云端沙箱), 执行串行化避免同一工作区并发写"""

    #: 内部管理文件前缀(运行时自身投放到工作区的控制文件, 不作为产物回传)
    INTERNAL_PREFIXES = ("_codebiu_", ".codebiu")
    #: 产物回读列表上限(按产生顺序保留最近的)
    MAX_RECENT_FILES = 50

    def __init__(
        self,
        session_id: str,
        backend: SandboxBackend,
        *,
        ttl_s: int,
        fallback_from: str | None = None,
        max_workspace_bytes: int = 64 * 1024 * 1024,
    ) -> None:
        self.session_id = session_id
        self.backend = backend
        self.ttl_s = ttl_s
        self.fallback_from = fallback_from
        self.max_workspace_bytes = max_workspace_bytes
        self.created_at = time.time()
        self.last_used_at = self.created_at
        self._lock = asyncio.Lock()
        self._fingerprints: dict[str, str] = {}
        self._sizes: dict[str, int] = {}
        # 本次会话累计产生的产物(新增/修改, 跳过内部管理文件), 供调用方跨多次执行回读
        self._recent: dict[str, dict] = {}

    # ############################## 生命周期 ##############################
    async def initialize(self) -> None:
        await self.backend.open()
        await self._snapshot()

    async def close(self) -> None:
        try:
            await self.backend.close()
        finally:
            self._fingerprints, self._sizes = {}, {}

    @property
    def workspace_count(self) -> int:
        return len(self._sizes)

    def expired(self, now: float | None = None) -> bool:
        return (now or time.time()) - self.last_used_at > self.ttl_s

    def info(self, now: float | None = None) -> dict:
        now = now or time.time()
        return {
            "session_id": self.session_id,
            "backend": self.backend.key,
            "fallback_from": self.fallback_from,
            "created_at": self.created_at,
            "last_used_at": self.last_used_at,
            "expires_in_s": max(0, int(self.ttl_s - (now - self.last_used_at))),
            "files": len(self._sizes),
            "bytes": sum(self._sizes.values()),
        }

    # ############################## 文件 ##############################
    async def put_files(self, files: dict[str, str | bytes]) -> list[str]:
        async with self._lock:
            # 调用方投放的文件必须通过路径校验(拒绝 .. 穿越与保留前缀)
            for rel in files:
                safe_relpath(rel)
            paths = await self.backend.put_files(files)
            await self._snapshot()  # 调用方投放的文件视为已知输入, 不计入下次变更
            self.last_used_at = time.time()
            return paths

    async def read_file(self, path: str) -> bytes:
        return await self.backend.read_file(path)

    async def list_files(self) -> list[FileInfo]:
        return await self.backend.list_files()

    # ############################## 执行 ##############################
    async def exec(self, request: ExecRequest) -> tuple[ExecResult, dict]:
        """执行一次: 返回结果 + 本次变更(added/modified/deleted + 工作区体积)"""
        async with self._lock:
            before = dict(self._fingerprints)
            result = await self.backend.run(request)
            after = await self._snapshot()
            self.last_used_at = time.time()
            changes = {
                "added": sorted(set(after) - set(before)),
                "modified": sorted(p for p in set(after) & set(before) if after[p] != before[p]),
                "deleted": sorted(set(before) - set(after)),
                "workspace_bytes": sum(self._sizes.values()),
                "over_limit": sum(self._sizes.values()) > self.max_workspace_bytes,
            }
            self._remember(changes)
            return result, changes

    # ############################## 产物累积 ##############################
    def _remember(self, changes: dict) -> None:
        """把本次新增/修改文件记入产物清单(跳过内部管理文件与已删除文件)"""
        for path, action in (
            *((p, "added") for p in changes.get("added", [])),
            *((p, "modified") for p in changes.get("modified", [])),
        ):
            if path.startswith(self.INTERNAL_PREFIXES):
                continue
            # 已记录过的文件保持首次动作(add → 后续 modified 不降级)
            self._recent.setdefault(
                path,
                {"path": path, "size": self._sizes.get(path, 0), "action": action},
            )
            self._recent[path]["size"] = self._sizes.get(path, 0)
        for path in changes.get("deleted", []):
            self._recent.pop(path, None)
        # 超出上限时丢弃最早产生(按插入顺序)的条目
        overflow = len(self._recent) - self.MAX_RECENT_FILES
        for path in list(self._recent)[: max(0, overflow)]:
            self._recent.pop(path, None)

    def take_recent_changes(self) -> list[dict]:
        """取出并清空本会话累计产生的文件清单(按产生顺序)

        与单次 exec 返回的 changes 不同: 这里跨多次执行累积, 调用方(如问答流程)
        在整轮结束时一次性拿到"本轮工作区产出的所有产物", 无需关心中间执行了几次。
        """
        items = list(self._recent.values())
        self._recent = {}
        return items

    # ############################## 内部: 指纹 ##############################
    async def _snapshot(self) -> dict[str, str]:
        files = await self.backend.list_files()
        prints: dict[str, str] = {}
        self._sizes = {f.path: f.size for f in files}
        if len(files) > 300:  # 文件过多时仅按体积比对, 避免逐文件读取拖慢执行
            prints = {f.path: f"size:{f.size}" for f in files}
        else:
            for info in files:
                try:
                    prints[info.path] = fingerprint(await self.backend.read_file(info.path))
                except SandboxError:
                    prints[info.path] = f"size:{info.size}"
        self._fingerprints = prints
        return prints

    # ############################## 结果回读 ##############################
    async def read_changed_text(self, changes: dict, *, max_files: int = 8, max_bytes: int = 256 * 1024) -> dict:
        """把变更文件读成文本(供一次性调用方/模型直接消费; 二进制或超限的文件跳过)"""
        result: dict[str, str] = {}
        total = 0
        for path in [*changes.get("added", []), *changes.get("modified", [])][:max_files]:
            size = self._sizes.get(path, 0)
            if size > max_bytes or total + size > max_bytes * 4:
                continue
            try:
                data = await self.backend.read_file(path)
            except SandboxError:
                continue
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                continue
            result[path] = text
            total += len(data)
        return result
