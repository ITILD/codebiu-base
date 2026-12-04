"""权限认证模块 user 数据访问层"""

from sqlmodel.ext.asyncio.session import AsyncSession
from sqlmodel import select, func, update, delete, or_
from common.utils.db.schema.pagination import (
    PaginationParams,
)
from common.config.db import DaoRel
from common.utils.fastapi_ex.exceptions import NotFoundError
from module_authorization.do.user import User, UserCreate, UserUpdate
from module_authorization.do.user import UserResponse


class UserDao:
    @DaoRel
    async def add(
        self, user: UserCreate, session: AsyncSession | None = None
    )->UserResponse:
        """
        新增用户记录
        :param user: 用户创建数据
        :param session: 可选数据库会话
        :return: 新创建用户信息
        """
        db_user = User.model_validate(user.model_dump(exclude_unset=True))
        session.add(db_user)
        await session.flush()
        # 去除密码字段 转换为响应模型
        user_data = db_user.model_dump(exclude={"password"})
        return UserResponse.model_validate(user_data)
    
    @DaoRel
    async def delete(self, id, session: AsyncSession | None = None):
        """
        删除用户记录
        :param id: 要删除的用户ID
        :param session: 可选数据库会话
        """
        user = await session.get(User, id)
        if not user:
            raise NotFoundError(f"未找到ID为 {id} 的用户")
        await session.delete(user)
        await session.flush()

    @DaoRel
    async def batch_delete(self, ids: list[str], session: AsyncSession | None = None) -> int:
        """
        批量删除用户记录(不存在的ID静默跳过)
        :param ids: 要删除的用户ID列表
        :param session: 可选数据库会话
        :return: 实际删除的记录数
        """
        stmt = delete(User).where(User.id.in_(ids))
        result = await session.exec(stmt)
        await session.flush()
        return result.rowcount

    @DaoRel
    async def update(
        self,
        user_id: str,
        user: UserUpdate,
        session: AsyncSession | None = None,
    ):
        """
        直接更新用户记录(不先查询)
        :param user_id: 要更新的用户ID
        :param user: 用户更新数据
        :param session: 可选数据库会话
        :return: 更新成功的用户ID
        :raises: ValueError 如果用户不存在
        """
        # 准备更新数据(排除未设置的字段)
        update_data = user.model_dump(exclude_unset=True)

        # 执行直接更新
        stmt = update(User).where(User.id == user_id).values(**update_data)

        result = await session.exec(stmt)

        # 检查是否实际更新了记录
        if result.rowcount == 0:
            raise NotFoundError(f"未找到ID为 {user_id} 的用户")
        await session.flush()

    @DaoRel
    async def batch_update_status(
        self, ids: list[str], is_active: bool, session: AsyncSession | None = None
    ) -> int:
        """
        批量更新用户启用状态
        :param ids: 用户ID列表
        :param is_active: 目标状态
        :param session: 可选数据库会话
        :return: 实际更新条数
        """
        stmt = update(User).where(User.id.in_(ids)).values(is_active=is_active)
        result = await session.exec(stmt)
        await session.flush()
        return result.rowcount

    @DaoRel
    async def get(self, id, session: AsyncSession | None = None):
        """
        查询单个用户
        :param id: 要查询的用户ID
        :param session: 可选数据库会话
        :return: 用户对象，未找到返回None(由 service 层映射 404)
        """
        user = await session.get(User, id)
        if not user:
            return None
        user_data = user.model_dump(exclude={"password"})
        return UserResponse.model_validate(user_data)

    @DaoRel
    async def get_by_username(self, username, session: AsyncSession | None = None):
        """
        根据用户名查询用户
        :param username: 用户名
        :param session: 可选数据库会话
        :return: 用户对象，未找到返回None
        """
        stmt = select(User).where(User.username == username)
        result = await session.exec(stmt)
        return result.first()

    @DaoRel
    async def get_display_names(
        self, ids: list[str], session: AsyncSession | None = None
    ) -> dict[str, str]:
        """批量取用户展示名(id → 昵称, 昵称为空回退用户名; 用于共享内容作者展示)"""
        if not ids:
            return {}
        stmt = select(User.id, User.username, User.nickname).where(User.id.in_(set(ids)))
        result = await session.exec(stmt)
        return {
            row[0]: (row[2] or row[1] or row[0])
            for row in result.all()
        }

    @DaoRel
    async def search_ids_by_username(
        self, username: str, session: AsyncSession | None = None
    ) -> list[str]:
        """
        按用户名模糊搜索用户ID列表(管理员按所有者过滤模型配置等场景使用)
        :param username: 用户名模糊关键字
        :param session: 可选数据库会话
        :return: 匹配的用户ID列表
        """
        stmt = select(User.id).where(User.username.contains(username))
        result = await session.exec(stmt)
        return list(result.all())

    @DaoRel
    async def search_for_invite(
        self,
        keyword: str,
        exclude_ids: list[str] | None = None,
        limit: int = 10,
        session: AsyncSession | None = None,
    ) -> list[User]:
        """共享邀请场景的用户搜索: 用户名/昵称模糊匹配, 排除自己与已入群用户"""
        like = f"%{keyword}%"
        stmt = select(User).where(
            User.is_active == True,  # noqa: E712
            or_(User.username.contains(like), User.nickname.contains(like)),
        )
        if exclude_ids:
            stmt = stmt.where(User.id.notin_(exclude_ids))
        stmt = stmt.order_by(User.username.asc()).limit(max(1, min(limit, 20)))
        return list((await session.exec(stmt)).all())

    @DaoRel
    async def list_paged(
        self,
        pagination: PaginationParams,
        session: AsyncSession | None = None,
        username: str | None = None,
        nickname: str | None = None,
        is_active: bool | None = None,
    ):
        """
        分页查询用户列表(支持多字段过滤)
        :param pagination: 分页参数
        :param session: 可选数据库会话
        :param username: 用户名模糊匹配
        :param nickname: 昵称模糊匹配
        :param is_active: 状态精确过滤(启用/禁用)
        :return: 用户列表
        """
        conditions = []
        if username:
            conditions.append(User.username.contains(username))
        if nickname:
            conditions.append(User.nickname.contains(nickname))
        if is_active is not None:
            conditions.append(User.is_active == is_active)

        statement = select(User)
        if conditions:
            statement = statement.where(*conditions)
        # 固定排序: 避免无 ORDER BY 时跨页查询结果顺序漂移(新用户在前)
        statement = statement.order_by(User.created_at.desc())
        statement = statement.offset(pagination.offset).limit(pagination.limit)
        result = await session.exec(statement)
        return result.all()

    @DaoRel
    async def count(
        self,
        session: AsyncSession | None = None,
        username: str | None = None,
        nickname: str | None = None,
        is_active: bool | None = None,
    ):
        """
        获取用户总数(与列表过滤条件保持一致)
        :param session: 可选数据库会话
        :param username: 用户名模糊匹配
        :param nickname: 昵称模糊匹配
        :param is_active: 状态精确过滤(启用/禁用)
        :return: 用户总数
        """
        conditions = []
        if username:
            conditions.append(User.username.contains(username))
        if nickname:
            conditions.append(User.nickname.contains(nickname))
        if is_active is not None:
            conditions.append(User.is_active == is_active)

        statement = select(func.count()).select_from(User)
        if conditions:
            statement = statement.where(*conditions)
        result = await session.exec(statement)
        return result.one()