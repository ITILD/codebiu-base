"""生活共享群组服务: 建群/邀请链接/成员管理/模块开关 + 日程冲突检测

设计:
- 群组是「多人共享空间」, 三件套记录通过 group_id 归属群组;
- 群主可开启/关闭 博客/日程/记账 共享模块, 关闭后成员立即看不到该模块;
- 邀请改为「搜索用户 → 生成 7 天有效链接 → 对方确认加入」, 不再使用邀请码;
- 成员退出/群组解散时, 其共享记录自动还原为个人数据(不丢数据、不泄露)。
"""

import logging
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from common.config.db import DaoRel
from common.utils.fastapi_ex.exceptions import BusinessError, NotFoundError
from module_authorization.dao.user import UserDao
from module_life.dao.group import (
    LifeGroupDao,
    LifeGroupDataDao,
    LifeGroupInviteDao,
    LifeGroupMemberDao,
    ensure_group_member,
    ensure_group_owner,
)
from module_life.dao.life import LifeDao
from module_life.do.life import (
    LifeGroup,
    LifeGroupInvite,
    LifeGroupMember,
    LifeScheduleEvent,
)

logger = logging.getLogger(__name__)

MODULE_KEYS = ("blog", "schedule", "account")
MODULE_LABELS = {"blog": "博客", "schedule": "日程", "account": "记账"}
MODULE_FLAGS = {
    "blog": "share_blog",
    "schedule": "share_schedule",
    "account": "share_account",
}


def normalize_modules(modules: list[str] | None, default: tuple[str, ...] = ("blog",)) -> list[str]:
    """规范化模块列表(去重/过滤非法值); 空则回退默认值"""
    picked = [m for m in (modules or []) if m in MODULE_KEYS]
    ordered = [m for m in MODULE_KEYS if m in set(picked)]
    return ordered or list(default)


class LifeGroupService:
    """群组业务"""

    def __init__(
        self,
        group_dao=None,
        group_member_dao=None,
        group_invite_dao=None,
        group_data_dao=None,
        user_dao=None,
        schedule_dao=None,
    ):
        # 依赖注入(默认实例化只是为了兼容既有调用; 不再使用模块级单例)
        self.group_dao = group_dao or LifeGroupDao()
        self.group_member_dao = group_member_dao or LifeGroupMemberDao()
        self.group_invite_dao = group_invite_dao or LifeGroupInviteDao()
        self.group_data_dao = group_data_dao or LifeGroupDataDao()
        self.user_dao = user_dao or UserDao()
        self.schedule_dao = schedule_dao or LifeDao(LifeScheduleEvent)

    @DaoRel
    async def create(self, user_id: str, name: str, modules: list[str] | None = None) -> dict:
        """创建群组(创建者自动成为群主); modules 默认只共享博客"""
        name = name.strip()
        if not name:
            raise BusinessError("群组名称不能为空")
        picked = normalize_modules(modules, ("blog",))
        group = await self.group_dao.add(
            LifeGroup(
                id=uuid4().hex,
                name=name[:100],
                owner_user_id=user_id,
                share_blog="blog" in picked,
                share_schedule="schedule" in picked,
                share_account="account" in picked,
            )
        )
        await self.group_member_dao.add(
            LifeGroupMember(
                id=uuid4().hex,
                group_id=group.id,
                user_id=user_id,
                role="owner",
            )
        )
        return await self._group_dict(group, "owner")

    @DaoRel(read_only=True)
    async def list_mine(self, user_id: str) -> list[dict]:
        """我加入的群组(含成员数与本人角色)"""
        pairs = await self.group_dao.list_by_user(user_id)
        return [await self._group_dict(group, role) for group, role in pairs]

    @DaoRel
    async def rename(self, user_id: str, group_id: str, name: str) -> dict:
        """重命名群组(仅群主)"""
        group = await ensure_group_owner(group_id, user_id)
        name = (name or "").strip()
        if not name:
            raise BusinessError("群组名称不能为空")
        group.name = name[:100]
        group.updated_at = datetime.now(timezone.utc)
        await self.group_dao.update(group)
        return await self._group_dict(group, "owner")

    @DaoRel
    async def update_sharing(self, user_id: str, group_id: str, modules: list[str]) -> dict:
        """调整群组共享模块(仅群主); 关闭后成员立即不可见"""
        group = await ensure_group_owner(group_id, user_id)
        picked = normalize_modules(modules, tuple())
        group.share_blog = "blog" in picked
        group.share_schedule = "schedule" in picked
        group.share_account = "account" in picked
        group.updated_at = datetime.now(timezone.utc)
        await self.group_dao.update(group)
        return await self._group_dict(group, "owner")

    @DaoRel
    async def delete(self, user_id: str, group_id: str) -> None:
        """解散群组(仅群主); 共享记录还原为个人数据"""
        await ensure_group_owner(group_id, user_id)
        await self.group_data_dao.detach_group_records(group_id)
        await self.group_invite_dao.delete_by_group(group_id)
        await self.group_member_dao.delete_by_group(group_id)
        group = await self.group_dao.get(group_id)
        if group is not None:
            await self.group_dao.delete(group)

    @DaoRel(read_only=True)
    async def members(self, user_id: str, group_id: str) -> list[dict]:
        """群组成员列表(成员可看)"""
        await ensure_group_member(group_id, user_id)
        rows = await self.group_member_dao.list_by_group(group_id)
        names = await self.user_dao.get_display_names([m.user_id for m in rows])
        return [
            {
                "user_id": m.user_id,
                "name": names.get(m.user_id, m.user_id),
                "role": m.role,
                "joined_at": m.joined_at,
            }
            for m in rows
        ]

    @DaoRel(read_only=True)
    async def search_users(
        self, user_id: str, keyword: str, group_id: str | None = None
    ) -> list[dict]:
        """搜索可邀请的用户(排除自己/已禁用/已在群组内)"""
        keyword = (keyword or "").strip()
        if not keyword:
            return []
        exclude = [user_id]
        if group_id:
            await ensure_group_member(group_id, user_id)
            members = await self.group_member_dao.list_by_group(group_id)
            exclude.extend(m.user_id for m in members)
        users = await self.user_dao.search_for_invite(keyword, exclude_ids=exclude, limit=10)
        return [
            {
                "user_id": u.id,
                "username": u.username,
                "name": u.nickname or u.username,
                "avatar": u.avatar,
            }
            for u in users
        ]

    @DaoRel
    async def create_invite(
        self,
        user_id: str,
        group_id: str,
        invitee_user_id: str,
        expires_in_days: int = 7,
    ) -> dict:
        """生成邀请链接(默认 7 天); 同一群组对同一用户只保留最新一条"""
        await ensure_group_member(group_id, user_id)
        target = await self.user_dao.get(invitee_user_id)
        if target is None:
            raise NotFoundError("受邀用户不存在")
        if not target.is_active:
            raise BusinessError("该用户已被禁用")
        if target.id == user_id:
            raise BusinessError("不能邀请自己")
        if await self.group_member_dao.get(group_id, target.id) is not None:
            raise BusinessError("该用户已在群组中")

        days = max(1, min(int(expires_in_days or 7), 30))
        await self.group_invite_dao.revoke_pending(group_id, target.id)
        invite = await self.group_invite_dao.add(
            LifeGroupInvite(
                id=uuid4().hex,
                group_id=group_id,
                inviter_user_id=user_id,
                invitee_user_id=target.id,
                token=secrets.token_urlsafe(32),
                status="pending",
                expires_at=datetime.now(timezone.utc) + timedelta(days=days),
            )
        )
        group_row = await self.group_dao.get(group_id)
        inviter_name = (await self.user_dao.get_display_names([user_id])).get(user_id, user_id)
        return {
            "token": invite.token,
            "join_path": f"/life/join?token={invite.token}",
            "expires_at": invite.expires_at,
            "expires_in_days": days,
            "group_id": group_id,
            "group_name": group_row.name if group_row else "",
            "member_count": await self.group_dao.count_members(group_id),
            "modules": self._modules(group_row) if group_row else [],
            "inviter_name": inviter_name,
            "invitee": {
                "user_id": target.id,
                "username": target.username,
                "name": target.nickname or target.username,
            },
        }

    @DaoRel(read_only=True)
    async def preview_invite(self, token: str, user_id: str) -> dict:
        """邀请详情(点击链接后展示, 由前端让用户确认是否加入)"""
        invite = await self.group_invite_dao.get_by_token(token)
        if invite is None:
            raise NotFoundError("邀请链接不存在或已失效")
        group = await self.group_dao.get(invite.group_id)
        if group is None:
            raise NotFoundError("群组已解散")

        now = datetime.now(timezone.utc)
        expires_at = self._as_utc(invite.expires_at)
        expired = expires_at <= now
        is_invitee = invite.invitee_user_id == user_id
        already_member = await self.group_member_dao.get(group.id, user_id) is not None
        names = await self.user_dao.get_display_names(
            [invite.inviter_user_id, invite.invitee_user_id]
        )

        can_join = (
            invite.status == "pending"
            and not expired
            and is_invitee
            and not already_member
        )
        message = ""
        if already_member:
            message = "你已在该群组中"
        elif invite.status == "accepted":
            message = "该邀请已被使用"
        elif invite.status == "declined":
            message = "该邀请已被拒绝"
        elif invite.status == "revoked":
            message = "该邀请已被新的邀请替代"
        elif expired:
            message = "邀请链接已过期"
        elif not is_invitee:
            message = "该邀请链接不是发给当前账号的"

        return {
            "token": token,
            "group_id": group.id,
            "group_name": group.name,
            "modules": self._modules(group),
            "member_count": await self.group_dao.count_members(group.id),
            "inviter_name": names.get(invite.inviter_user_id, invite.inviter_user_id),
            "invitee_name": names.get(invite.invitee_user_id, invite.invitee_user_id),
            "expires_at": invite.expires_at,
            "status": invite.status,
            "expired": expired,
            "already_member": already_member,
            "is_invitee": is_invitee,
            "can_join": can_join,
            "message": message,
        }

    @DaoRel
    async def accept_invite(self, token: str, user_id: str) -> dict:
        """接受邀请(只允许受邀用户本人, 且链接未过期)"""
        invite = await self.group_invite_dao.get_by_token(token)
        if invite is None:
            raise NotFoundError("邀请链接不存在或已失效")
        if invite.invitee_user_id != user_id:
            raise BusinessError("该邀请链接不是发给当前账号的")
        if invite.status != "pending":
            raise BusinessError("该邀请已失效")
        if self._as_utc(invite.expires_at) <= datetime.now(timezone.utc):
            raise BusinessError("邀请链接已过期")

        group = await self.group_dao.get(invite.group_id)
        if group is None:
            raise NotFoundError("群组已解散")

        member = await self.group_member_dao.get(group.id, user_id)
        if member is None:
            member = await self.group_member_dao.add(
                LifeGroupMember(
                    id=uuid4().hex,
                    group_id=group.id,
                    user_id=user_id,
                    role="member",
                )
            )
        invite.status = "accepted"
        invite.accepted_at = datetime.now(timezone.utc)
        await self.group_invite_dao.update(invite)
        return await self._group_dict(group, member.role)

    @DaoRel
    async def decline_invite(self, token: str, user_id: str) -> None:
        """拒绝邀请"""
        invite = await self.group_invite_dao.get_by_token(token)
        if invite is None:
            raise NotFoundError("邀请链接不存在或已失效")
        if invite.invitee_user_id != user_id:
            raise BusinessError("该邀请链接不是发给当前账号的")
        if invite.status == "pending":
            invite.status = "declined"
            await self.group_invite_dao.update(invite)

    @DaoRel
    async def remove_member(self, user_id: str, group_id: str, target_user_id: str) -> None:
        """移除成员(仅群主, 不能移除群主); 该成员的共享记录还原为个人数据"""
        group = await ensure_group_owner(group_id, user_id)
        if target_user_id == group.owner_user_id:
            raise BusinessError("群主不能被移除")
        member = await self.group_member_dao.get(group_id, target_user_id)
        if member is None:
            raise NotFoundError("该用户不在群组中")
        await self.group_data_dao.detach_user_records(group_id, target_user_id)
        await self.group_member_dao.delete(member)

    @DaoRel
    async def import_personal(self, user_id: str, group_id: str) -> dict:
        """把本人尚未共享的个人数据合并进群组(成员主动操作)"""
        await ensure_group_member(group_id, user_id)
        return await self.group_data_dao.import_personal(group_id, user_id)

    @DaoRel(read_only=True)
    async def conflicts(self, user_id: str, group_id: str, event_date: str) -> dict:
        """群组某天的日程时间冲突(仅比较含开始/结束时间的时段日程)"""
        await ensure_group_module(group_id, user_id, "schedule")
        rows = await self.schedule_dao.schedule_on_date(group_id, event_date)
        timed = [
            r for r in rows if r.start_time and r.end_time and r.end_time > r.start_time
        ]
        names = await self.user_dao.get_display_names(list({r.owner_user_id for r in timed}))
        conflicts: list[dict] = []
        for i, a in enumerate(timed):
            for b in timed[i + 1 :]:
                start = max(a.start_time, b.start_time)
                end = min(a.end_time, b.end_time)
                if start < end:
                    conflicts.append(
                        {
                            "overlap_start": start,
                            "overlap_end": end,
                            "a": self._event_brief(a, names),
                            "b": self._event_brief(b, names),
                        }
                    )
        return {"date": event_date, "count": len(conflicts), "conflicts": conflicts}

    async def _group_dict(self, group: LifeGroup, role: str) -> dict:
        """群组响应(附成员数/本人角色/共享模块)"""
        count = await self.group_dao.count_members(group.id)
        return {
            "id": group.id,
            "name": group.name,
            "owner_user_id": group.owner_user_id,
            "my_role": role,
            "member_count": count,
            "modules": self._modules(group),
            "share_blog": bool(group.share_blog),
            "share_schedule": bool(group.share_schedule),
            "share_account": bool(group.share_account),
            "created_at": group.created_at,
            "updated_at": group.updated_at,
        }

    @staticmethod
    def _modules(group: LifeGroup) -> list[str]:
        """群组已开启的共享模块"""
        return [
            key
            for key, flag in MODULE_FLAGS.items()
            if getattr(group, flag, False)
        ]

    @staticmethod
    def _as_utc(value: datetime) -> datetime:
        """统一为 UTC 时区(兼容数据库返回的无时区时间)"""
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)

    @staticmethod
    def _event_brief(row, names: dict[str, str]) -> dict:
        """冲突展示所需的日程摘要"""
        return {
            "id": row.id,
            "title": row.title,
            "owner_user_id": row.owner_user_id,
            "owner_name": names.get(row.owner_user_id, row.owner_user_id),
            "start_time": row.start_time,
            "end_time": row.end_time,
        }


async def ensure_group_module(group_id: str, user_id: str, module_key: str) -> LifeGroup:
    """校验群组成员 + 该模块已开启共享"""
    await ensure_group_member(group_id, user_id)
    group = await LifeGroupDao().get(group_id)
    if group is None:
        raise NotFoundError("群组不存在")
    flag = MODULE_FLAGS.get(module_key)
    if flag and not getattr(group, flag, False):
        label = MODULE_LABELS.get(module_key, module_key)
        raise BusinessError(f"群主未开启{label}共享")
    return group
