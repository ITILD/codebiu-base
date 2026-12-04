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
        group_id: str | None = None,
        session: AsyncSession | None = None,
    ):
        """分页查询

        - 群组(group_id 非空): 返回群组内所有成员共享的记录(成员校验在服务层)
        - 博客: scope=mine 本人全部; scope=public 已发布(公开广场)
        - 日程/记账: 默认按属主过滤; keyword 匹配标题/摘要/备注/类别
        """
        conditions = self._conditions(user_id, scope, keyword, group_id)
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

    def _conditions(self, user_id: str, scope: str, keyword: str, group_id: str | None):
        """列表/统计共用的过滤条件(群组优先, 其次公开广场/属主)"""
        conditions = []
        if group_id:
            conditions.extend([
                self.model.group_id == group_id,
                self.model.is_private == False,  # noqa: E712  隐秘内容不进入群组
            ])
        elif scope == "public" and self.model is LifeBlogPost:
            conditions.extend([
                LifeBlogPost.is_public == True,  # noqa: E712
                LifeBlogPost.is_private == False,  # noqa: E712
            ])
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
        return conditions

    @DaoRel
    async def count(
        self,
        user_id: str,
        scope: str = "mine",
        keyword: str = "",
        group_id: str | None = None,
        session: AsyncSession | None = None,
    ) -> int:
        """统计与 list_page 同口径的总数"""
        conditions = self._conditions(user_id, scope, keyword, group_id)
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
    async def schedule_on_date(
        self, group_id: str, event_date: str, session: AsyncSession | None = None
    ) -> list:
        """群组某天的全部日程(用于时间冲突检测)"""
        statement = (
            select(LifeScheduleEvent)
            .where(
                LifeScheduleEvent.group_id == group_id,
                LifeScheduleEvent.event_date == event_date,
                LifeScheduleEvent.is_private == False,  # noqa: E712
            )
            .order_by(LifeScheduleEvent.start_time.asc())
        )
        return list((await session.exec(statement)).all())

    @DaoRel
    async def account_summary(
        self,
        user_id: str,
        month: str = "",
        group_id: str | None = None,
        session: AsyncSession | None = None,
    ) -> list:
        """记账按月分组聚合(kind/category 维度, 服务层再汇总)

        group_id 非空时统计整个群组的共享流水, 否则仅本人。
        """
        conditions = []
        if group_id:
            conditions.extend([
                LifeAccountRecord.group_id == group_id,
                LifeAccountRecord.is_private == False,  # noqa: E712
            ])
        else:
            conditions.append(LifeAccountRecord.owner_user_id == user_id)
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

    @DaoRel
    async def account_summary_by_owner(
        self,
        group_id: str,
        month: str = "",
        session: AsyncSession | None = None,
    ) -> list:
        """群组记账按成员聚合(用于共享空间的成员分摊展示)"""
        conditions = [
            LifeAccountRecord.group_id == group_id,
            LifeAccountRecord.is_private == False,  # noqa: E712
        ]
        if month:
            conditions.append(LifeAccountRecord.occurred_date.startswith(month))
        statement = (
            select(
                LifeAccountRecord.owner_user_id,
                LifeAccountRecord.kind,
                func.sum(LifeAccountRecord.amount),
            )
            .where(*conditions)
            .group_by(LifeAccountRecord.owner_user_id, LifeAccountRecord.kind)
        )
        return list((await session.exec(statement)).all())

