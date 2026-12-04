"""生活共享群组数据访问层: 群组 / 成员 / 数据归属迁移"""

from sqlmodel import func, select, update
from sqlmodel.ext.asyncio.session import AsyncSession

from common.config.db import DaoRel
from common.utils.fastapi_ex.exceptions import BusinessError, NotFoundError
from module_life.do.life import (
    LifeAccountRecord,
    LifeBlogPost,
    LifeGroup,
    LifeGroupInvite,
    LifeGroupMember,
    LifeScheduleEvent,
)

_LIFE_MODELS = (LifeBlogPost, LifeScheduleEvent, LifeAccountRecord)


class LifeGroupDao:
    """群组 CRUD"""

    @DaoRel
    async def add(self, group: LifeGroup, session: AsyncSession | None = None) -> LifeGroup:
        """新增群组"""
        session.add(group)
        await session.flush()
        return group

    @DaoRel
    async def get(self, group_id: str, session: AsyncSession | None = None):
        """按ID查询群组"""
        return (await session.exec(select(LifeGroup).where(LifeGroup.id == group_id))).first()

    @DaoRel
    async def update(self, group: LifeGroup, session: AsyncSession | None = None):
        """更新群组(名称/时间由服务层设置)"""
        session.add(group)
        await session.flush()
        return group

    @DaoRel
    async def delete(self, group: LifeGroup, session: AsyncSession | None = None) -> None:
        """删除群组"""
        await session.delete(group)
        await session.flush()

    @DaoRel
    async def list_by_user(self, user_id: str, session: AsyncSession | None = None):
        """查询用户加入的群组(含本人角色)"""
        stmt = (
            select(LifeGroup, LifeGroupMember.role)
            .join(LifeGroupMember, LifeGroupMember.group_id == LifeGroup.id)
            .where(LifeGroupMember.user_id == user_id)
            .order_by(LifeGroup.created_at.desc())
        )
        return list((await session.exec(stmt)).all())

    @DaoRel
    async def count_members(self, group_id: str, session: AsyncSession | None = None) -> int:
        """群组成员数"""
        stmt = (
            select(func.count())
            .select_from(LifeGroupMember)
            .where(LifeGroupMember.group_id == group_id)
        )
        return (await session.exec(stmt)).one()


class LifeGroupMemberDao:
    """群组成员 CRUD"""

    @DaoRel
    async def add(self, member: LifeGroupMember, session: AsyncSession | None = None):
        """新增成员"""
        session.add(member)
        await session.flush()
        return member

    @DaoRel
    async def get(self, group_id: str, user_id: str, session: AsyncSession | None = None):
        """查询单个成员关系"""
        stmt = select(LifeGroupMember).where(
            LifeGroupMember.group_id == group_id,
            LifeGroupMember.user_id == user_id,
        )
        return (await session.exec(stmt)).first()

    @DaoRel
    async def list_by_group(self, group_id: str, session: AsyncSession | None = None):
        """群组成员列表(群主优先)"""
        stmt = (
            select(LifeGroupMember)
            .where(LifeGroupMember.group_id == group_id)
            .order_by(LifeGroupMember.joined_at.asc())
        )
        return list((await session.exec(stmt)).all())

    @DaoRel
    async def delete(self, member: LifeGroupMember, session: AsyncSession | None = None) -> None:
        """移除成员"""
        await session.delete(member)
        await session.flush()

    @DaoRel
    async def delete_by_group(self, group_id: str, session: AsyncSession | None = None) -> None:
        """清空群组成员"""
        from sqlmodel import delete as sql_delete

        await session.exec(sql_delete(LifeGroupMember).where(LifeGroupMember.group_id == group_id))
        await session.flush()


class LifeGroupInviteDao:
    """群组邀请链接 CRUD"""

    @DaoRel
    async def add(self, invite: LifeGroupInvite, session: AsyncSession | None = None):
        """新增邀请"""
        session.add(invite)
        await session.flush()
        return invite

    @DaoRel
    async def get_by_token(self, token: str, session: AsyncSession | None = None):
        """按令牌查询邀请"""
        stmt = select(LifeGroupInvite).where(LifeGroupInvite.token == token)
        return (await session.exec(stmt)).first()

    @DaoRel
    async def update(self, invite: LifeGroupInvite, session: AsyncSession | None = None):
        """更新邀请状态"""
        session.add(invite)
        await session.flush()
        return invite

    @DaoRel
    async def revoke_pending(
        self, group_id: str, invitee_user_id: str, session: AsyncSession | None = None
    ) -> None:
        """把同一群组对同一用户的旧邀请置为失效, 避免多份有效链接"""
        await session.exec(
            update(LifeGroupInvite)
            .where(
                LifeGroupInvite.group_id == group_id,
                LifeGroupInvite.invitee_user_id == invitee_user_id,
                LifeGroupInvite.status == "pending",
            )
            .values(status="revoked")
        )
        await session.flush()

    @DaoRel
    async def delete_by_group(self, group_id: str, session: AsyncSession | None = None) -> None:
        """群组解散时清理邀请"""
        from sqlmodel import delete as sql_delete

        await session.exec(sql_delete(LifeGroupInvite).where(LifeGroupInvite.group_id == group_id))
        await session.flush()


class LifeGroupDataDao:
    """群组数据归属: 成员退出/群组解散时把共享数据还原为个人数据"""

    @DaoRel
    async def import_personal(
        self, group_id: str, user_id: str, session: AsyncSession | None = None
    ) -> dict:
        """把某成员尚未共享且非隐秘的个人数据合并进群组"""
        counts: dict[str, int] = {}
        for model in _LIFE_MODELS:
            result = await session.exec(
                update(model)
                .where(
                    model.owner_user_id == user_id,
                    model.group_id.is_(None),
                    model.is_private == False,  # noqa: E712
                )
                .values(group_id=group_id)
            )
            counts[model.__tablename__] = result.rowcount or 0
        await session.flush()
        return counts

    @DaoRel
    async def detach_user_records(
        self, group_id: str, user_id: str, session: AsyncSession | None = None
    ) -> None:
        """把某成员在该群组下的记录转为个人数据"""
        for model in _LIFE_MODELS:
            await session.exec(
                update(model)
                .where(model.group_id == group_id, model.owner_user_id == user_id)
                .values(group_id=None)
            )
        await session.flush()

    @DaoRel
    async def detach_group_records(self, group_id: str, session: AsyncSession | None = None) -> None:
        """群组解散时把所有共享记录还原为各自的个人数据"""
        for model in _LIFE_MODELS:
            await session.exec(
                update(model).where(model.group_id == group_id).values(group_id=None)
            )
        await session.flush()


async def ensure_group_member(group_id: str, user_id: str) -> LifeGroupMember:
    """校验用户是否群组成员(不是则 403 业务错误)"""
    member = await LifeGroupMemberDao().get(group_id, user_id)
    if member is None:
        raise BusinessError("仅群组成员可访问该共享空间")
    return member


async def ensure_group_owner(group_id: str, user_id: str) -> LifeGroup:
    """校验用户是否群主(不是则 403 业务错误)"""
    group = await LifeGroupDao().get(group_id)
    if group is None:
        raise NotFoundError("群组不存在")
    if group.owner_user_id != user_id:
        raise BusinessError("仅群主可执行该操作")
    return group


async def is_group_owner(group_id: str, user_id: str) -> bool:
    """判断用户是否群主(不存在/不是均返回 False)"""
    group = await LifeGroupDao().get(group_id)
    return bool(group and group.owner_user_id == user_id)
