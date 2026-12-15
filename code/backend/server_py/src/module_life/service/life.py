"""生活三件套业务服务: 三资源同构 CRUD + 群组共享 + 记账汇总

可见性规则:
- 个人: 默认仅本人可见; 写入群组(group_id)后对群组成员共享
- 博客: mine 本人全部(含草稿); public 仅已发布(公开广场, 只读)
- 群组: 成员可读群组内全部共享记录; 写操作限记录创建者/群主/管理员
- 记账: 群组汇总合并全部成员流水, 并给出成员分摊
"""

import logging
from datetime import datetime, timezone
from uuid import uuid4

from common.config.db import DaoRel
from common.utils.fastapi_ex.exceptions import BusinessError, NotFoundError
from common.utils.db.schema.pagination import PaginationParams, PaginationResponse
from module_authorization.dao.user import UserDao
from module_life.dao.group import is_group_owner
from module_life.dao.life import LifeDao
from module_life.service.group import ensure_group_module
from module_life.do.life import (
    LifeAccountRecord,
    LifeBlogPost,
    LifeScheduleEvent,
)

logger = logging.getLogger(__name__)

_MODULE_OF_MODEL = {
    LifeBlogPost: "blog",
    LifeScheduleEvent: "schedule",
    LifeAccountRecord: "account",
}


def _with_owner_name(row, owner_name: str) -> dict:
    """表模型 → 响应字典(附加作者展示名, 前端共享列表直接可用; 内部派生列不外泄)"""
    data = row.model_dump()
    data.pop("image_refs", None)
    data["owner_name"] = owner_name or row.owner_user_id
    return data


class LifeService:
    """三资源同构服务(dao 由构造传入)"""

    def __init__(self, dao, response_model=None, user_dao=None):
        """依赖注入构造器"""
        self.dao = dao
        self.response_model = response_model
        self.user_dao = user_dao or UserDao()

    @DaoRel(read_only=True)
    async def list_page(
        self,
        user_id: str,
        pagination: PaginationParams,
        scope: str = "mine",
        keyword: str = "",
        group_id: str | None = None,
    ) -> PaginationResponse:
        """分页查询(个人/公开广场/群组共享)"""
        if group_id:
            await ensure_group_module(group_id, user_id, _MODULE_OF_MODEL[self.dao.model])
        items = await self.dao.list_page(
            user_id=user_id,
            scope=scope,
            keyword=keyword,
            offset=pagination.offset,
            limit=pagination.limit,
            group_id=group_id,
        )
        total = await self.dao.count(
            user_id=user_id, scope=scope, keyword=keyword, group_id=group_id
        )
        names = await self.user_dao.get_display_names(
            list({row.owner_user_id for row in items})
        )
        return PaginationResponse.create(
            [
                _with_owner_name(row, names.get(row.owner_user_id, row.owner_user_id))
                for row in items
            ],
            total,
            pagination,
        )

    async def _get_writable(self, row_id: str, user_id: str, is_admin: bool = False):
        """取可管理的行(创建者/群主/管理员)"""
        row = await self.dao.get(row_id)
        if row is None:
            raise NotFoundError("记录不存在")
        if row.owner_user_id == user_id or is_admin:
            return row
        if row.group_id and await is_group_owner(row.group_id, user_id):
            return row
        raise BusinessError("仅记录创建者、群主或管理员可操作该记录")

    @DaoRel
    async def create(self, user_id: str, req) -> object:
        """创建记录(登录即可, 归属本人; 隐秘内容强制个人, 指定 group_id 时校验模块)"""
        data = req.model_dump()
        data.pop("id", None)
        if data.get("is_private"):
            # 隐秘: 仅本人可见, 绝不进入群组
            data["group_id"] = None
        group_id = data.get("group_id")
        if group_id:
            await ensure_group_module(group_id, user_id, _MODULE_OF_MODEL[self.dao.model])
        row = self.dao.model(id=uuid4().hex, owner_user_id=user_id, **data)
        return await self.dao.add(row)

    @DaoRel
    async def update(self, row_id: str, user_id: str, req, is_admin: bool = False) -> object:
        """更新记录(创建者/群主/管理员); 隐秘内容自动退出群组"""
        row = await self._get_writable(row_id, user_id, is_admin)
        data = req.model_dump(exclude_unset=True)
        data.pop("id", None)
        data.pop("owner_user_id", None)
        if data.get("is_private"):
            data["group_id"] = None
        elif "group_id" in data and data["group_id"]:
            await ensure_group_module(
                data["group_id"], user_id, _MODULE_OF_MODEL[self.dao.model]
            )
        for k, v in data.items():
            setattr(row, k, v)
        if getattr(row, "is_private", False) and row.group_id:
            row.group_id = None
        return await self.dao.update(row)

    @DaoRel
    async def delete(self, row_id: str, user_id: str, is_admin: bool = False) -> None:
        """删除记录(创建者/群主/管理员)"""
        row = await self._get_writable(row_id, user_id, is_admin)
        await self.dao.delete(row)


class AccountSummaryService:
    """记账月度汇总(个人或群组合并)"""

    def __init__(self, account_dao=None, user_dao=None):
        self.account_dao = account_dao or LifeDao(LifeAccountRecord)
        self.user_dao = user_dao or UserDao()

    @DaoRel(read_only=True)
    async def summary(
        self, user_id: str, month: str = "", group_id: str | None = None
    ) -> dict:
        """按月汇总收入/支出/结余与分类明细

        :param month: YYYY-MM(空则默认当月)
        :param group_id: 非空时合并该群组全部成员的共享流水
        """
        if not month:
            month = datetime.now(timezone.utc).strftime("%Y-%m")
        if group_id:
            await ensure_group_module(group_id, user_id, "account")
        rows = await self.account_dao.account_summary(
            user_id=user_id, month=month, group_id=group_id
        )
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
        result = {
            "month": month,
            "income": round(income, 2),
            "expense": round(expense, 2),
            "balance": round(income - expense, 2),
            "categories": [
                {"category": c, "amount": round(v, 2)}
                for c, v in sorted(categories.items(), key=lambda kv: -abs(kv[1]))
            ],
        }
        if group_id:
            result["group_id"] = group_id
            result["by_member"] = await self._member_breakdown(group_id, month)
        return result

    async def _member_breakdown(self, group_id: str, month: str) -> list[dict]:
        """群组内每人收入/支出(按支出倒序)"""
        rows = await self.account_dao.account_summary_by_owner(group_id=group_id, month=month)
        agg: dict[str, dict[str, float]] = {}
        for owner_id, kind, total in rows:
            item = agg.setdefault(owner_id, {"income": 0.0, "expense": 0.0})
            item[kind] = item.get(kind, 0.0) + float(total or 0)
        names = await self.user_dao.get_display_names(list(agg))
        members = [
            {
                "user_id": uid,
                "name": names.get(uid, uid),
                "income": round(v.get("income", 0.0), 2),
                "expense": round(v.get("expense", 0.0), 2),
                "balance": round(v.get("income", 0.0) - v.get("expense", 0.0), 2),
            }
            for uid, v in agg.items()
        ]
        return sorted(members, key=lambda m: -m["expense"])
