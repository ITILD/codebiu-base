"""生活三件套控制器: 记账 /life/account CRUD + 月度汇总"""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from common.utils.db.schema.pagination import PaginationParams, PaginationResponse
from module_life.config.server import module_app
from module_life.dao.life import LifeDao
from module_life.do.life import LifeAccountRecord
from module_life.service.life import AccountSummaryService, LifeService
from module_authorization.dependencies.auth import get_current_user_id
from module_authorization.dependencies.permission import check_permission


class AccountCreate(BaseModel):
    """创建请求"""

    kind: str = Field(..., pattern=r"^(income|expense)$", description="income/expense")
    category: str = Field(default="其他", max_length=50, description="类别")
    amount: float = Field(..., gt=0, description="金额(正数)")
    note: str = Field(default="", max_length=500, description="备注")
    occurred_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$", description="YYYY-MM-DD")
    is_private: bool = Field(default=False, description="隐秘: 仅本人可见(不共享)")
    group_id: str | None = Field(default=None, description="共享群组ID(空=仅自己)")


class AccountUpdate(BaseModel):
    """更新请求(部分字段)"""

    kind: str | None = Field(default=None, pattern=r"^(income|expense)$")
    category: str | None = Field(default=None, max_length=50)
    amount: float | None = Field(default=None, gt=0)
    note: str | None = Field(default=None, max_length=500)
    occurred_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    is_private: bool | None = Field(default=None, description="隐秘: 仅本人可见")
    group_id: str | None = Field(default=None, description="共享群组ID(空=移出群组)")


router = APIRouter()


def get_account_service() -> LifeService:
    """服务依赖"""
    return LifeService(LifeDao(LifeAccountRecord), LifeAccountRecord)


@router.get("/account", summary="记账流水", response_model=PaginationResponse)
async def list_records(
    pagination: PaginationParams = Depends(),
    keyword: str = Query("", description="按类别/备注模糊搜索"),
    group_id: str | None = Query(None, description="共享群组ID(非空时返回群组共享流水)"),
    current_user_id: str = Depends(get_current_user_id),
    service: LifeService = Depends(get_account_service),
) -> PaginationResponse:
    """记账流水分页(按发生日期倒序)"""
    return await service.list_page(current_user_id, pagination, "mine", keyword, group_id)


@router.get("/account/summary", summary="月度汇总")
async def account_summary(
    month: str = Query("", description="YYYY-MM(空则当月)"),
    group_id: str | None = Query(None, description="共享群组ID(非空时合并群组流水)"),
    current_user_id: str = Depends(get_current_user_id),
) -> dict:
    """记账月度汇总(收入/支出/结余/分类明细; 群组附成员分摊)"""
    return await AccountSummaryService().summary(current_user_id, month, group_id)


@router.post("/account", summary="新增记账")
async def create_record(
    req: AccountCreate,
    current_user_id: str = Depends(get_current_user_id),
    service: LifeService = Depends(get_account_service),
) -> dict:
    """新增记账流水(登录即可)"""
    row = await service.create(current_user_id, req)
    return {"id": row.id}


@router.put("/account/{record_id}", summary="更新记账")
async def update_record(
    record_id: str,
    req: AccountUpdate,
    current_user_id: str = Depends(get_current_user_id),
    service: LifeService = Depends(get_account_service),
) -> dict:
    """更新记账(属主或管理员)"""
    is_admin = await check_permission(current_user_id, "sys", "user", "manage")
    await service.update(record_id, current_user_id, req, is_admin)
    return {"detail": "已更新"}


@router.delete("/account/{record_id}", summary="删除记账")
async def delete_record(
    record_id: str,
    current_user_id: str = Depends(get_current_user_id),
    service: LifeService = Depends(get_account_service),
) -> dict:
    """删除记账(属主或管理员)"""
    is_admin = await check_permission(current_user_id, "sys", "user", "manage")
    await service.delete(record_id, current_user_id, is_admin)
    return {"detail": "已删除"}


# 注册路由
module_app.include_router(router, tags=["生活-记账"])
