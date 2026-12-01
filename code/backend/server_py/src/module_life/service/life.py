"""生活三件套业务服务: 三资源同构 CRUD + 可见性控制 + 记账汇总

可见性规则(与主流应用一致):
- 博客: mine 本人全部(含草稿); public 仅已发布(公开广场, 只读)
- 日程/记账: 纯个人数据, 恒按属主过滤
- 写操作: 仅属主或管理员
"""

import logging
from datetime import datetime, timezone
from uuid import uuid4

from common.utils.fastapi_ex.exceptions import BusinessError, NotFoundError
from common.utils.db.schema.pagination import PaginationParams, PaginationResponse
from module_life.dao.life import account_dao, blog_dao, schedule_dao
from module_life.do.life import (
    LifeAccountRecord,
    LifeBlogPost,
    LifeScheduleEvent,
)

logger = logging.getLogger(__name__)


class LifeService:
    """三资源同构服务(dao 由构造传入)"""

    def __init__(self, dao, response_model):
        """依赖注入构造器"""
        self.dao = dao
        self.response_model = response_model

    async def list_page(
        self, user_id: str, pagination: PaginationParams, scope: str = "mine", keyword: str = ""
    ) -> PaginationResponse:
        """分页查询(mine=本人; public=公开广场只读)"""
        items = await self.dao.list_page(
            user_id=user_id,
            scope=scope,
            keyword=keyword,
            offset=pagination.offset,
            limit=pagination.limit,
        )
        total = await self.dao.count(user_id=user_id, scope=scope, keyword=keyword)
        return PaginationResponse.create(
            [
                self.response_model.model_validate(row, from_attributes=True)
                for row in items
            ],
            total,
            pagination,
        )

    async def _get_owned(self, row_id: str, user_id: str, is_admin: bool = False):
        """取可管理的行(不存在统一 404; public scope 的他人条目仅作展示不放行修改)"""
        row = await self.dao.get(row_id)
        if row is None:
            raise NotFoundError("记录不存在")
        if row.owner_user_id != user_id and not is_admin:
            raise BusinessError("仅属主或管理员可操作该记录")
        return row

    async def create(self, user_id: str, req) -> object:
        """创建记录(登录即可, 归属本人)"""
        data = req.model_dump()
        data.pop("id", None)
        row = self.dao.model(id=uuid4().hex, owner_user_id=user_id, **data)
        row = await self.dao.add(row)
        return self.response_model.model_validate(row, from_attributes=True)

    async def update(self, row_id: str, user_id: str, req, is_admin: bool = False) -> object:
        """更新记录(仅属主或管理员)"""
        row = await self._get_owned(row_id, user_id, is_admin)
        data = req.model_dump(exclude_unset=True)
        data.pop("id", None)
        data.pop("owner_user_id", None)
        for k, v in data.items():
            setattr(row, k, v)
        row = await self.dao.update(row)
        return self.response_model.model_validate(row, from_attributes=True)

    async def delete(self, row_id: str, user_id: str, is_admin: bool = False) -> None:
        """删除记录(仅属主或管理员)"""
        row = await self._get_owned(row_id, user_id, is_admin)
        await self.dao.delete(row)


class AccountSummaryService:
    """记账月度汇总(纯个人数据)"""

    async def summary(self, user_id: str, month: str = "") -> dict:
        """按月汇总收入/支出/结余与分类明细

        :param month: YYYY-MM(空则默认当月)
        """
        if not month:
            month = datetime.now(timezone.utc).strftime("%Y-%m")
        rows = await account_dao.account_summary(user_id=user_id, month=month)
        income = expense = 0.0
        categories: dict[str, float] = {}
        for kind, category, total in rows:
            total = float(total or 0)
            if kind == "income":
                income += total
                key = f"收 · {category}"
            else:
                expense += total
                key = category
            categories[key] = categories.get(key, 0) + total
        return {
            "month": month,
            "income": round(income, 2),
            "expense": round(expense, 2),
            "balance": round(income - expense, 2),
            "categories": [
                {"category": c, "amount": round(v, 2)}
                for c, v in sorted(categories.items(), key=lambda kv: -abs(kv[1]))
            ],
        }
