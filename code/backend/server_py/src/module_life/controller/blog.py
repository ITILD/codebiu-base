"""生活三件套控制器: 博客 /life/blog CRUD"""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from common.utils.db.schema.pagination import PaginationParams, PaginationResponse
from module_life.config.server import module_app
from module_life.dao.life import LifeDao
from module_life.do.life import LifeBlogPost
from module_life.service.life import LifeService
from module_authorization.dependencies.auth import get_current_user_id
from module_authorization.dependencies.permission import check_permission


class BlogCreate(BaseModel):
    """创建请求"""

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


router = APIRouter()


def get_blog_service() -> LifeService:
    """服务依赖"""
    return LifeService(LifeDao(LifeBlogPost), LifeBlogPost)


@router.get("/blog", summary="博客列表", response_model=PaginationResponse)
async def list_posts(
    pagination: PaginationParams = Depends(),
    scope: str = Query("mine", description="mine=本人; public=公开广场(只读)"),
    keyword: str = Query("", description="按标题/摘要/正文模糊搜索"),
    group_id: str | None = Query(None, description="共享群组ID(非空时返回群组共享文章)"),
    current_user_id: str = Depends(get_current_user_id),
    service: LifeService = Depends(get_blog_service),
) -> PaginationResponse:
    """博客分页列表(按更新时间倒序)"""
    return await service.list_page(current_user_id, pagination, scope, keyword, group_id)


@router.post("/blog", summary="创建博客")
async def create_post(
    req: BlogCreate,
    current_user_id: str = Depends(get_current_user_id),
    service: LifeService = Depends(get_blog_service),
) -> dict:
    """创建博客文章(登录即可)"""
    row = await service.create(current_user_id, req)
    return {"id": row.id}


@router.put("/blog/{post_id}", summary="更新博客")
async def update_post(
    post_id: str,
    req: BlogUpdate,
    current_user_id: str = Depends(get_current_user_id),
    service: LifeService = Depends(get_blog_service),
) -> dict:
    """更新博客(属主或管理员)"""
    is_admin = await check_permission(current_user_id, "sys", "user", "manage")
    await service.update(post_id, current_user_id, req, is_admin)
    return {"detail": "已更新"}


@router.delete("/blog/{post_id}", summary="删除博客")
async def delete_post(
    post_id: str,
    current_user_id: str = Depends(get_current_user_id),
    service: LifeService = Depends(get_blog_service),
) -> dict:
    """删除博客(属主或管理员)"""
    is_admin = await check_permission(current_user_id, "sys", "user", "manage")
    await service.delete(post_id, current_user_id, is_admin)
    return {"detail": "已删除"}


# 注册路由
module_app.include_router(router, tags=["生活-博客"])
