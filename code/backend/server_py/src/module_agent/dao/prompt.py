"""提示词库数据访问层"""

from sqlmodel import or_, select
from sqlmodel.ext.asyncio.session import AsyncSession

from common.config.db import DaoRel
from module_agent.do.prompt import AgentPrompt


class AgentPromptDao:
    @DaoRel
    async def add(self, data: AgentPrompt, session: AsyncSession | None = None) -> AgentPrompt:
        """新增提示词"""
        session.add(data)
        await session.flush()
        return data

    @DaoRel
    async def get(self, prompt_id: str, session: AsyncSession | None = None) -> AgentPrompt | None:
        """按ID查询"""
        statement = select(AgentPrompt).where(AgentPrompt.id == prompt_id)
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
    ) -> list[AgentPrompt]:
        """分页查询提示词

        - scope=mine: 本人创建的全部 + 公开的(合并列表)
        - scope=public: 仅 is_public=true 的所有人内容
        - keyword: 模糊匹配名称/描述
        """
        conditions = []
        if scope == "public":
            conditions.append(AgentPrompt.is_public == True)  # noqa: E712
        else:
            conditions.append(
                or_(AgentPrompt.owner_user_id == user_id, AgentPrompt.is_public == True)  # noqa: E712
            )
        if keyword:
            like = f"%{keyword}%"
            conditions.append(
                or_(AgentPrompt.name.contains(like), AgentPrompt.description.contains(like))
            )
        statement = (
            select(AgentPrompt)
            .where(*conditions)
            .order_by(AgentPrompt.updated_at.desc())
            .offset(offset)
            .limit(limit)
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
        if scope == "public":
            conditions.append(AgentPrompt.is_public == True)  # noqa: E712
        else:
            conditions.append(
                or_(AgentPrompt.owner_user_id == user_id, AgentPrompt.is_public == True)  # noqa: E712
            )
        if keyword:
            like = f"%{keyword}%"
            conditions.append(
                or_(AgentPrompt.name.contains(like), AgentPrompt.description.contains(like))
            )
        from sqlmodel import func

        statement = select(func.count()).select_from(AgentPrompt).where(*conditions)
        return (await session.exec(statement)).one()

    @DaoRel
    async def update(self, prompt: AgentPrompt, session: AsyncSession | None = None) -> AgentPrompt:
        """更新提示词"""
        from datetime import datetime, timezone

        prompt.updated_at = datetime.now(timezone.utc)
        session.add(prompt)
        await session.flush()
        return prompt

    @DaoRel
    async def delete(self, prompt: AgentPrompt, session: AsyncSession | None = None) -> None:
        """删除提示词"""
        await session.delete(prompt)
        await session.flush()
