"""生活三件套数据访问层: 三资源同构泛型 CRUD"""

from datetime import datetime, timezone

from sqlmodel import func, or_, select
from sqlmodel.ext.asyncio.session import AsyncSession

from common.config.db import DaoRel
from module_life.do.life import LifeAccountRecord, LifeBlogPost, LifeScheduleEvent


class LifeDao:
    """三资源同构 DAO(模型作为类属性由子类/构造指定)

    T 为 SQLModel 表模型; 统一按 updated_at / 业务日期排序。
    """

    def __init__(self, model):
        """指定表模型"""
        self.model = model

    @DaoRel
    async def add(self, data, session: AsyncSession | None = None):
        """新增记录"""
        session.add(data)
        await session.flush()
        return data

    @DaoRel
    async def get(self, row_id: str, session: AsyncSession | None = None):
        """按ID查询"""
        statement = select(self.model).where(self.model.id == row_id)
        return (await session.exec(statement)).first()

    @DaoRel
    async def list_page(
        self,
        user_id: str,
        scope: str = "mine",
        keyword: str = "",
        offset: int = 0,
        limit: int = 20,
        session: AsyncSession | None = None,
    ):
        """分页查询

        - 博客: scope=mine 本人全部; scope=public 已发布(公开广场)
        - 日程/记账: 纯个人数据, scope 参数忽略, 恒按属主过滤
        - keyword: 匹配标题/摘要/备注/类别(按各模型存在的字段)
        """
        conditions = []
        if scope == "public" and self.model is LifeBlogPost:
            conditions.append(LifeBlogPost.is_public == True)  # noqa: E712
        else:
            conditions.append(self.model.owner_user_id == user_id)
        if keyword:
            like = f"%{keyword}%"
            fields = [
                getattr(self.model, f)
                for f in ("title", "summary", "note", "category", "content_md")
                if hasattr(self.model, f)
            ]
            conditions.append(or_(*[f.contains(like) for f in fields]))
        # 排序: 博客按更新时间倒序; 日程按日期正序(便于分组); 记账按发生日期倒序
        if self.model is LifeScheduleEvent:
            order_cols = (LifeScheduleEvent.event_date.asc(), LifeScheduleEvent.start_time.asc())
        elif self.model is LifeAccountRecord:
            order_cols = (LifeAccountRecord.occurred_date.desc(), LifeAccountRecord.created_at.desc())
        else:
            order_cols = (LifeBlogPost.updated_at.desc(),)
        statement = (
            select(self.model).where(*conditions).order_by(*order_cols).offset(offset).limit(limit)
        )
        return list((await session.exec(statement)).all())

    @DaoRel
    async def count(
        self,
        user_id: str,
        scope: str = "mine",
        keyword: str = "",
        session: AsyncSession | None = None,
    ) -> int:
        """统计与 list_page 同口径的总数"""
        conditions = []
        if scope == "public" and self.model is LifeBlogPost:
            conditions.append(LifeBlogPost.is_public == True)  # noqa: E712
        else:
            conditions.append(self.model.owner_user_id == user_id)
        if keyword:
            like = f"%{keyword}%"
            fields = [
                getattr(self.model, f)
                for f in ("title", "summary", "note", "category", "content_md")
                if hasattr(self.model, f)
            ]
            conditions.append(or_(*[f.contains(like) for f in fields]))
        statement = select(func.count()).select_from(self.model).where(*conditions)
        return (await session.exec(statement)).one()

    @DaoRel
    async def update(self, row, session: AsyncSession | None = None):
        """更新记录(刷新 updated_at)"""
        row.updated_at = datetime.now(timezone.utc)
        session.add(row)
        await session.flush()
        return row

    @DaoRel
    async def delete(self, row, session: AsyncSession | None = None) -> None:
        """删除记录"""
        await session.delete(row)
        await session.flush()

    @DaoRel
    async def account_summary(
        self,
        user_id: str,
        month: str = "",
        session: AsyncSession | None = None,
    ) -> list:
        """记账按月分组聚合(kind/category 维度, 服务层再汇总; 纯个人数据)"""
        conditions = [LifeAccountRecord.owner_user_id == user_id]
        if month:
            conditions.append(LifeAccountRecord.occurred_date.startswith(month))
        statement = (
            select(
                LifeAccountRecord.kind,
                LifeAccountRecord.category,
                func.sum(LifeAccountRecord.amount),
            )
            .where(*conditions)
            .group_by(LifeAccountRecord.kind, LifeAccountRecord.category)
        )
        return list((await session.exec(statement)).all())


# 三资源单例
blog_dao = LifeDao(LifeBlogPost)
schedule_dao = LifeDao(LifeScheduleEvent)
account_dao = LifeDao(LifeAccountRecord)
