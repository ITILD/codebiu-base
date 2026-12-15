"""生活-博客 AI 辅助创作控制器(REQ-022): 图片上传/鉴权读图 + 选中文本润色 + 文生图/图生图

只做参数校验、登录校验与调度 service; 提示词组装、模型解析、落库与可见性均在 BlogAiService。
错误口径由 BizFastAPI 统一映射: ValueError/BusinessError → 400, NotFoundError → 404, ForbiddenError → 403。
"""

from fastapi import APIRouter, Depends, UploadFile, File as FastAPIFile, status
from fastapi.responses import StreamingResponse

from module_authorization.dependencies.auth import get_current_user_id
from module_file.dependencies.filesystem import get_file_service
from module_file.service.filesystem import FileService
from module_life.config.server import module_app
from module_life.do.blog_ai import (
    BlogAiImageRequest,
    BlogAiImageResponse,
    BlogAiPolishRequest,
    BlogAiPolishResponse,
    BlogImageUploadResult,
)
from module_life.service.blog_ai import BlogAiService

router = APIRouter()


def get_blog_ai_service(
    file_service: FileService = Depends(get_file_service),
) -> BlogAiService:
    """服务依赖(统一文件服务按文件模块依赖工厂注入)"""
    return BlogAiService(file_service=file_service)


@router.post(
    "/blog/image",
    summary="上传博客图片",
    status_code=status.HTTP_201_CREATED,
    response_model=BlogImageUploadResult,
)
async def upload_blog_image(
    file: UploadFile = FastAPIFile(..., description="图片文件(png/jpg/jpeg/webp/gif, ≤10MB)"),
    current_user_id: str = Depends(get_current_user_id),
    service: BlogAiService = Depends(get_blog_ai_service),
) -> BlogImageUploadResult:
    """上传本地图片到 /博客图片/<user_id>/, 返回可直接写入正文 Markdown 的引用路径"""
    content = await file.read()
    return BlogImageUploadResult(
        **await service.upload_image(current_user_id, file.filename or "", content)
    )


@router.get("/blog/image/{entry_id}", summary="读取博客图片(创建者或可见文章引用)")
async def read_blog_image(
    entry_id: str,
    current_user_id: str = Depends(get_current_user_id),
    service: BlogAiService = Depends(get_blog_ai_service),
) -> StreamingResponse:
    """鉴权读图: 登录态仅 Bearer 头, 前端用 authFetch 取 blob 渲染; 同源流式返回不走 S3 302"""
    mime_type, stream = await service.open_image(current_user_id, entry_id)
    return StreamingResponse(
        stream,
        media_type=mime_type,
        headers={"Cache-Control": "private, max-age=86400"},
    )


@router.post(
    "/blog/ai/polish", summary="选中文本 AI 优化", response_model=BlogAiPolishResponse
)
async def polish_blog_text(
    req: BlogAiPolishRequest,
    current_user_id: str = Depends(get_current_user_id),
    service: BlogAiService = Depends(get_blog_ai_service),
) -> BlogAiPolishResponse:
    """选中文字按指令交 chat 模型优化(非流式, 用户绑定模型优先); 结果由用户确认后写回正文"""
    return BlogAiPolishResponse(**await service.polish(current_user_id, req.text, req.instruction))


@router.post(
    "/blog/ai/image", summary="生成配图(文生图 / 传参考图即改图)", response_model=BlogAiImageResponse
)
async def generate_blog_image(
    req: BlogAiImageRequest,
    current_user_id: str = Depends(get_current_user_id),
    service: BlogAiService = Depends(get_blog_ai_service),
) -> BlogAiImageResponse:
    """文生图; 传 image_entry_id(选中的博客图片)即图生图改图。结果落库后返回持久引用"""
    return BlogAiImageResponse(
        **await service.generate_image(current_user_id, req.prompt, req.image_entry_id, req.size)
    )


module_app.include_router(router, tags=["生活-博客AI"])
