"""沙箱 API(FEAT-SANDBOX-001, 通用暴露通道 /sandbox)

- 会话式(长时间运行): POST /sessions → POST /sessions/{id}/exec 多次 → 读文件 → DELETE
- 一次性: POST /oneshot(文件 + 脚本) → 结果 + 变更文件, 临时工作区自动销毁
- 非 AI 调用与运维入口: 文件投放/列举/下载, 后端状态与端到端探测

权限: sandbox:session:read(查询/状态) / :write(建会话/投放文件/关闭) / :exec(执行/探测)
"""

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from module_sandbox.config.server import module_app
from module_sandbox.service.base import ExecRequest, SandboxError
from module_sandbox.service.manager import get_manager
from module_authorization.dependencies.permission import require_permission
from common.utils.fastapi_ex.exceptions import BusinessError, NotFoundError

router = APIRouter()


def _request_from_body(body: dict) -> ExecRequest:
    if not body.get("code") and not body.get("command"):
        raise BusinessError("需提供 code(脚本) 或 command(shell 命令)")
    return ExecRequest(
        language=str(body.get("language") or "python"),
        code=body.get("code"),
        command=body.get("command"),
        stdin=body.get("stdin"),
        files=dict(body.get("files") or {}),
        timeout_s=float(body.get("timeout_s") or 60),
    )


@router.get("/status", summary="沙箱后端状态与会话概况")
async def sandbox_status(
    _: str = Depends(require_permission("sandbox", "session", "read")),
) -> dict:
    return await get_manager().status()


@router.post("/probe", summary="沙箱端到端执行探测")
async def sandbox_probe(
    _: str = Depends(require_permission("sandbox", "session", "exec")),
) -> dict:
    return await get_manager().probe()


@router.get("/sessions", summary="会话列表")
async def list_sessions(
    _: str = Depends(require_permission("sandbox", "session", "read")),
) -> list[dict]:
    return await get_manager().list_sessions()


@router.post("/sessions", summary="创建/复用会话(工作区续跑)")
async def open_session(
    body: dict,
    _: str = Depends(require_permission("sandbox", "session", "write")),
) -> dict:
    """body: {session_id?, ttl_s?, backend?}; 同一 session_id 复用工作区并可继续执行"""
    try:
        session = await get_manager().open_session(
            session_id=body.get("session_id"),
            ttl_s=body.get("ttl_s"),
            backend=body.get("backend"),
        )
    except SandboxError as e:
        raise BusinessError(str(e))
    return session.info()


@router.get("/sessions/{session_id}", summary="会话详情")
async def get_session(
    session_id: str,
    _: str = Depends(require_permission("sandbox", "session", "read")),
) -> dict:
    try:
        session = await get_manager().get_session(session_id)
    except SandboxError as e:
        raise NotFoundError(str(e))
    return session.info()


@router.delete("/sessions/{session_id}", summary="关闭会话(销毁工作区)")
async def close_session(
    session_id: str,
    _: str = Depends(require_permission("sandbox", "session", "write")),
) -> dict:
    return {"closed": await get_manager().close_session(session_id)}


@router.post("/sessions/{session_id}/files", summary="投放文件到工作区")
async def put_files(
    session_id: str,
    body: dict,
    _: str = Depends(require_permission("sandbox", "session", "write")),
) -> dict:
    """body: {files: {"相对路径": "文本内容"}}"""
    files = body.get("files") or {}
    if not isinstance(files, dict) or not files:
        raise BusinessError("files 不能为空(路径 → 内容)")
    try:
        session = await get_manager().get_session(session_id)
        paths = await session.put_files(files)
    except SandboxError as e:
        raise BusinessError(str(e))
    return {"paths": paths}


@router.get("/sessions/{session_id}/files", summary="工作区文件列表")
async def list_files(
    session_id: str,
    _: str = Depends(require_permission("sandbox", "session", "read")),
) -> list[dict]:
    try:
        session = await get_manager().get_session(session_id)
        files = await session.list_files()
    except SandboxError as e:
        raise NotFoundError(str(e))
    return [{"path": item.path, "size": item.size} for item in files]


@router.get("/sessions/{session_id}/files/{path:path}", summary="读取工作区文件")
async def read_file(
    session_id: str,
    path: str,
    _: str = Depends(require_permission("sandbox", "session", "read")),
) -> Response:
    try:
        session = await get_manager().get_session(session_id)
        data = await session.read_file(path)
    except SandboxError as e:
        raise NotFoundError(str(e))
    try:
        return Response(content=data.decode("utf-8"), media_type="text/plain; charset=utf-8")
    except UnicodeDecodeError:
        return Response(content=data, media_type="application/octet-stream")


@router.post("/sessions/{session_id}/exec", summary="会话内执行(可重复调用以继续执行)")
async def exec_in_session(
    session_id: str,
    body: dict,
    _: str = Depends(require_permission("sandbox", "session", "exec")),
) -> dict:
    """body: {language?, code?, command?, stdin?, timeout_s?, files?}; 返回结果 + 变更文件"""
    request = _request_from_body(body)
    try:
        return await get_manager().exec_in_session(session_id, request)
    except SandboxError as e:
        raise BusinessError(str(e))


@router.post("/oneshot", summary="一次性执行(文件+脚本 → 结果+变更文件)")
async def oneshot(
    body: dict,
    _: str = Depends(require_permission("sandbox", "session", "exec")),
) -> dict:
    request = _request_from_body(body)
    try:
        return await get_manager().oneshot_result(request, backend=body.get("backend"))
    except SandboxError as e:
        raise BusinessError(str(e))


module_app.include_router(router, tags=["沙箱执行"])
