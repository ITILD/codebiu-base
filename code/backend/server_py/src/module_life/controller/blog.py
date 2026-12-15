"""生活三件套控制器: 博客 /life/blog CRUD + 详情 / 迁移知识库(REQ-023)"""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from common.utils.db.schema.pagination import PaginationParams, PaginationResponse
from module_life.config.server import module_app
from module_life.dao.life import LifeDao
from module_life.do.life import LifeBlogPost
from module_life.service.blog import BlogService
from module_authorization.dependencies.auth import get_current_user_id
from module_authorization.dependencies.permission import check_permission
from module_rag.dependencies.permission import enforce_project_permission


class BlogCreate(BaseModel):
    """创建请求(正文落默认博客知识库, 见 REQ-023)"""

    title: str = Field(..., min_length=1, max_length=200, description="标题")
    summary: str = Field(default="", max_length=500, description="摘要")
    content_md: str = Field(default="", description="正文(Markdown)")
    tags: list[str] = Field(default_factory=list, description="标签")
    is_public: bool = Field(default=False, description="是否公开")
    is_private: bool = Field(default=False, description="隐秘: 仅本人可见(不公开/不共享)")
    group_id: str | None = Field(default=None, description="共享群组ID(空=仅自己)")


class BlogUpdate(BaseModel):
    """更新请求(部分字段)"""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    summary: str | None = Field(default=None, max_length=500)
    content_md: str | None = Field(default=None)
    tags: list[str] | None = Field(default=None)
    is_public: bool | None = Field(default=None)
    is_private: bool | None = Field(default=None, description="隐秘: 仅本人可见")
    group_id: str | None = Field(default=None, description="共享群组ID(空=移出群组)")


class BlogMoveRequest(BaseModel):
    """文章迁移到其他知识库"""

    project_id: str = Field(..., description="目标知识库ID(需 doc:upload 权限)")


router = APIRouter()


def get_blog_service() -> BlogService:
    """服务依赖(正文文件经 module_rag.LibraryService 落知识库)"""
    return BlogService(LifeDao(LifeBlogPost), LifeBlogPost)


async def _is_admin(user_id: str) -> bool:
    return await check_permission(user_id, "sys", "user", "manage")


@router.get("/blog", summary="博客列表", response_model=PaginationResponse)
async def list_posts(
    pagination: PaginationParams = Depends(),
    scope: str = Query("mine", description="mine=本人; public=公开广场(只读)"),
    keyword: str = Query("", description="按标题/摘要模糊搜索"),
    group_id: str | None = Query(None, description="共享群组ID(非空时返回群组共享文章)"),
    current_user_id: str = Depends(get_current_user_id),
    service: BlogService = Depends(get_blog_service),
) -> PaginationResponse:
    """博客分页列表(按更新时间倒序; 不携带正文, 附所属知识库 project_id / project_name)"""
    return await service.list_page(current_user_id, pagination, scope, keyword, group_id)


@router.post("/blog", summary="创建博客")
async def create_post(
    req: BlogCreate,
    current_user_id: str = Depends(get_current_user_id),
    service: BlogService = Depends(get_blog_service),
) -> dict:
    """创建博客文章(登录即可): 正文以 <标题>.md 落入默认博客知识库(首次自动创建)"""
    row, warning = await service.create(current_user_id, req)
    return {"id": row.id, "project_id": row.project_id, "parse_warning": warning}


@router.get("/blog/{post_id}", summary="博客详情(正文从知识库读取)")
async def get_post(
    post_id: str,
    current_user_id: str = Depends(get_current_user_id),
    service: BlogService = Depends(get_blog_service),
) -> dict:
    """文章详情: 本人 / 公开广场 / 所属群组共享可见; content_missing=true 表示正文文件已从知识库删除"""
    return await service.get_detail(post_id, current_user_id)


@router.put("/blog/{post_id}", summary="更新博客")
async def update_post(
    post_id: str,
    req: BlogUpdate,
    current_user_id: str = Depends(get_current_user_id),
    service: BlogService = Depends(get_blog_service),
) -> dict:
    """更新博客(属主或管理员): 正文变化原地替换知识库文件并重新解析"""
    warning = await service.update(post_id, current_user_id, req, await _is_admin(current_user_id))
    return {"detail": "已更新", "parse_warning": warning}


@router.post("/blog/{post_id}/move", summary="迁移文章到其他知识库")
async def move_post(
    post_id: str,
    req: BlogMoveRequest,
    current_user_id: str = Depends(get_current_user_id),
    service: BlogService = Depends(get_blog_service),
) -> dict:
    """把文章正文文件迁移到目标知识库(属主 / 管理员 + 目标库 doc:upload; 同库 400)"""
    await enforce_project_permission(current_user_id, req.project_id, "doc", "upload")
    return await service.move(post_id, current_user_id, req.project_id, await _is_admin(current_user_id))


@router.delete("/blog/{post_id}", summary="删除博客")
async def delete_post(
    post_id: str,
    current_user_id: str = Depends(get_current_user_id),
    service: BlogService = Depends(get_blog_service),
) -> dict:
    """删除博客(属主或管理员): 同时删除知识库中的正文文件"""
    await service.delete(post_id, current_user_id, await _is_admin(current_user_id))
    return {"detail": "已删除"}


# 注册路由
module_app.include_router(router, tags=["生活-博客"])
