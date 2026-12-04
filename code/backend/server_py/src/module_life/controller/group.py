"""生活共享群组控制器: /life/group 建群/邀请链接/成员/模块开关/冲突检测"""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from module_life.config.server import module_app
from module_life.service.group import LifeGroupService
from module_authorization.dependencies.auth import get_current_user_id


class GroupCreate(BaseModel):
    """创建群组"""

    name: str = Field(..., min_length=1, max_length=100, description="群组名称")
    modules: list[str] | None = Field(
        default=None, description="共享模块: blog/schedule/account; 默认只共享博客"
    )


class GroupRename(BaseModel):
    """重命名群组"""

    name: str = Field(..., min_length=1, max_length=100, description="群组名称")


class GroupSharing(BaseModel):
    """群组共享模块开关"""

    modules: list[str] = Field(
        default_factory=list, description="要开启的模块: blog/schedule/account"
    )


class InviteCreate(BaseModel):
    """生成邀请链接"""

    user_id: str = Field(..., min_length=1, max_length=50, description="受邀用户ID")
    expires_in_days: int = Field(default=7, ge=1, le=30, description="有效期(天), 默认 7")


router = APIRouter()


def get_group_service() -> LifeGroupService:
    """群组服务依赖"""
    return LifeGroupService()


@router.get("/group", summary="我加入的群组")
async def list_groups(
    current_user_id: str = Depends(get_current_user_id),
    service: LifeGroupService = Depends(get_group_service),
) -> list:
    """当前用户的共享群组列表(含成员数、本人角色与共享模块)"""
    return await service.list_mine(current_user_id)


@router.post("/group", summary="创建群组")
async def create_group(
    req: GroupCreate,
    current_user_id: str = Depends(get_current_user_id),
    service: LifeGroupService = Depends(get_group_service),
) -> dict:
    """创建共享群组(创建者自动成为群主; modules 默认只开博客)"""
    return await service.create(current_user_id, req.name, req.modules)


@router.get("/group/user-search", summary="搜索可邀请用户")
async def search_users(
    keyword: str = Query(..., min_length=1, max_length=50, description="用户名/昵称"),
    group_id: str | None = Query(default=None, description="排除该群组已有成员"),
    current_user_id: str = Depends(get_current_user_id),
    service: LifeGroupService = Depends(get_group_service),
) -> list:
    """搜索用户用于分享邀请链接(只返回最小字段)"""
    return await service.search_users(current_user_id, keyword, group_id)


@router.post("/group/{group_id}/invites", summary="生成邀请链接")
async def create_invite(
    group_id: str,
    req: InviteCreate,
    current_user_id: str = Depends(get_current_user_id),
    service: LifeGroupService = Depends(get_group_service),
) -> dict:
    """为指定用户生成邀请链接(默认 7 天有效)"""
    return await service.create_invite(
        current_user_id, group_id, req.user_id, req.expires_in_days
    )


@router.get("/group/invite/{token}", summary="查看邀请详情")
async def preview_invite(
    token: str,
    current_user_id: str = Depends(get_current_user_id),
    service: LifeGroupService = Depends(get_group_service),
) -> dict:
    """点击邀请链接后展示群组信息与是否可加入"""
    return await service.preview_invite(token, current_user_id)


@router.post("/group/invite/{token}/accept", summary="接受邀请")
async def accept_invite(
    token: str,
    current_user_id: str = Depends(get_current_user_id),
    service: LifeGroupService = Depends(get_group_service),
) -> dict:
    """受邀用户确认加入群组"""
    return await service.accept_invite(token, current_user_id)


@router.post("/group/invite/{token}/decline", summary="拒绝邀请")
async def decline_invite(
    token: str,
    current_user_id: str = Depends(get_current_user_id),
    service: LifeGroupService = Depends(get_group_service),
) -> dict:
    """受邀用户拒绝加入"""
    await service.decline_invite(token, current_user_id)
    return {"detail": "已拒绝邀请"}


@router.put("/group/{group_id}/sharing", summary="设置共享模块")
async def update_sharing(
    group_id: str,
    req: GroupSharing,
    current_user_id: str = Depends(get_current_user_id),
    service: LifeGroupService = Depends(get_group_service),
) -> dict:
    """群主调整共享模块; 关闭后成员立即不可见"""
    return await service.update_sharing(current_user_id, group_id, req.modules)


@router.put("/group/{group_id}", summary="重命名群组")
async def rename_group(
    group_id: str,
    req: GroupRename,
    current_user_id: str = Depends(get_current_user_id),
    service: LifeGroupService = Depends(get_group_service),
) -> dict:
    """重命名群组(仅群主)"""
    return await service.rename(current_user_id, group_id, req.name)


@router.delete("/group/{group_id}", summary="解散群组")
async def delete_group(
    group_id: str,
    current_user_id: str = Depends(get_current_user_id),
    service: LifeGroupService = Depends(get_group_service),
) -> dict:
    """解散群组(仅群主); 共享记录会还原为个人数据"""
    await service.delete(current_user_id, group_id)
    return {"detail": "已解散"}


@router.get("/group/{group_id}/members", summary="群组成员")
async def list_members(
    group_id: str,
    current_user_id: str = Depends(get_current_user_id),
    service: LifeGroupService = Depends(get_group_service),
) -> list:
    """群组成员列表(成员可看)"""
    return await service.members(current_user_id, group_id)


@router.delete("/group/{group_id}/members/{user_id}", summary="移除群组成员")
async def remove_member(
    group_id: str,
    user_id: str,
    current_user_id: str = Depends(get_current_user_id),
    service: LifeGroupService = Depends(get_group_service),
) -> dict:
    """移除成员(仅群主); 该成员的共享记录还原为个人数据"""
    await service.remove_member(current_user_id, group_id, user_id)
    return {"detail": "已移除"}


@router.post("/group/{group_id}/import-personal", summary="合并个人数据")
async def import_personal(
    group_id: str,
    current_user_id: str = Depends(get_current_user_id),
    service: LifeGroupService = Depends(get_group_service),
) -> dict:
    """把本人尚未共享的博客/日程/记账合并进群组(隐秘内容不会合并)"""
    counts = await service.import_personal(current_user_id, group_id)
    return {"detail": "已合并个人数据", "counts": counts}


@router.get("/group/{group_id}/conflicts", summary="日程时间冲突")
async def schedule_conflicts(
    group_id: str,
    date: str = Query(..., pattern=r"^\d{4}-\d{2}-\d{2}$", description="日期 YYYY-MM-DD"),
    current_user_id: str = Depends(get_current_user_id),
    service: LifeGroupService = Depends(get_group_service),
) -> dict:
    """群组某天成员日程的时间冲突列表"""
    return await service.conflicts(current_user_id, group_id, date)


# 注册路由
module_app.include_router(router, tags=["生活-群组"])
