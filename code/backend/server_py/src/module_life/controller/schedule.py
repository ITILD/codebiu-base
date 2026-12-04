"""生活三件套控制器: 日程 /life/schedule CRUD"""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from common.utils.db.schema.pagination import PaginationParams, PaginationResponse
from module_life.config.server import module_app
from module_life.dao.life import LifeDao
from module_life.do.life import LifeScheduleEvent
from module_life.service.life import LifeService
from module_authorization.dependencies.auth import get_current_user_id
from module_authorization.dependencies.permission import check_permission


class ScheduleCreate(BaseModel):
    """创建请求"""

    title: str = Field(..., min_length=1, max_length=200, description="标题")
    note: str = Field(default="", max_length=2000, description="备注")
    event_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$", description="日期 YYYY-MM-DD")
    start_time: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$", description="HH:MM")
    end_time: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$", description="HH:MM")
    is_private: bool = Field(default=False, description="隐秘: 仅本人可见(不共享)")
    group_id: str | None = Field(default=None, description="共享群组ID(空=仅自己)")


class ScheduleUpdate(BaseModel):
    """更新请求(部分字段)"""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    note: str | None = Field(default=None, max_length=2000)
    event_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    start_time: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    end_time: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    is_private: bool | None = Field(default=None, description="隐秘: 仅本人可见")
    group_id: str | None = Field(default=None, description="共享群组ID(空=移出群组)")


router = APIRouter()


def get_schedule_service() -> LifeService:
    """服务依赖"""
    return LifeService(LifeDao(LifeScheduleEvent), LifeScheduleEvent)


@router.get("/schedule", summary="日程列表", response_model=PaginationResponse)
async def list_events(
    pagination: PaginationParams = Depends(),
    keyword: str = Query("", description="按标题/备注模糊搜索"),
    group_id: str | None = Query(None, description="共享群组ID(非空时返回群组共享日程)"),
    current_user_id: str = Depends(get_current_user_id),
    service: LifeService = Depends(get_schedule_service),
) -> PaginationResponse:
    """日程分页列表(按日期正序, 前端按日期分组)"""
    return await service.list_page(current_user_id, pagination, "mine", keyword, group_id)


@router.post("/schedule", summary="创建日程")
async def create_event(
    req: ScheduleCreate,
    current_user_id: str = Depends(get_current_user_id),
    service: LifeService = Depends(get_schedule_service),
) -> dict:
    """创建日程事件(登录即可)"""
    row = await service.create(current_user_id, req)
    return {"id": row.id}


@router.put("/schedule/{event_id}", summary="更新日程")
async def update_event(
    event_id: str,
    req: ScheduleUpdate,
    current_user_id: str = Depends(get_current_user_id),
    service: LifeService = Depends(get_schedule_service),
) -> dict:
    """更新日程(属主或管理员)"""
    is_admin = await check_permission(current_user_id, "sys", "user", "manage")
    await service.update(event_id, current_user_id, req, is_admin)
    return {"detail": "已更新"}


@router.delete("/schedule/{event_id}", summary="删除日程")
async def delete_event(
    event_id: str,
    current_user_id: str = Depends(get_current_user_id),
    service: LifeService = Depends(get_schedule_service),
) -> dict:
    """删除日程(属主或管理员)"""
    is_admin = await check_permission(current_user_id, "sys", "user", "manage")
    await service.delete(event_id, current_user_id, is_admin)
    return {"detail": "已删除"}


# 注册路由
module_app.include_router(router, tags=["生活-日程"])
