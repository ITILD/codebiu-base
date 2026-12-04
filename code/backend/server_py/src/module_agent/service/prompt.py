"""提示词库业务服务: CRUD + 可见性控制

可见性规则(与 Agent 一致):
- 普通用户: 公开或自己创建的提示词可见可引用; 仅能编辑/删除自己的
- 管理员(agent:manage): 全部可改删, 内置提示词不可改删
"""

import logging

from common.config.db import DaoRel
from common.utils.fastapi_ex.exceptions import BusinessError, NotFoundError
from common.utils.db.schema.pagination import PaginationParams, PaginationResponse
from module_agent.dao.prompt import AgentPromptDao
from module_agent.do.prompt import (
    AgentPrompt,
    AgentPromptCreate,
    AgentPromptResponse,
    AgentPromptUpdate,
)

logger = logging.getLogger(__name__)


class AgentPromptService:
    def __init__(self, prompt_dao: AgentPromptDao | None = None):
        """依赖注入构造器"""
        self.prompt_dao = prompt_dao or AgentPromptDao()

    @DaoRel(read_only=True)
    async def list_page(
        self, user_id: str, pagination: PaginationParams, scope: str = "mine", keyword: str = ""
    ) -> PaginationResponse:
        """分页查询提示词(mine=本人+公开合并; public=公开广场)"""
        items = await self.prompt_dao.list_page(
            user_id=user_id,
            scope=scope,
            keyword=keyword,
            offset=pagination.offset,
            limit=pagination.limit,
        )
        total = await self.prompt_dao.count(user_id=user_id, scope=scope, keyword=keyword)
        return PaginationResponse.create(
            [
                AgentPromptResponse.model_validate(p, from_attributes=True)
                for p in items
            ],
            total,
            pagination,
        )

    async def _get_owned(
        self, prompt_id: str, user_id: str, is_admin: bool = False
    ) -> AgentPrompt:
        """取可管理的提示词行(不可见/不存在统一 404)"""
        prompt = await self.prompt_dao.get(prompt_id)
        if prompt is None or not (
            is_admin or prompt.is_public or prompt.owner_user_id == user_id
        ):
            raise NotFoundError(f"未找到ID为 {prompt_id} 的提示词")
        return prompt

    async def create(self, user_id: str, req: AgentPromptCreate) -> AgentPromptResponse:
        """创建提示词(登录即可)"""
        prompt = AgentPrompt(
            name=req.name,
            description=req.description,
            content=req.content,
            owner_user_id=user_id,
            is_public=req.is_public,
            is_builtin=False,
        )
        prompt = await self.prompt_dao.add(prompt)
        return AgentPromptResponse.model_validate(prompt, from_attributes=True)

    async def update(
        self, prompt_id: str, user_id: str, req: AgentPromptUpdate, is_admin: bool = False
    ) -> AgentPromptResponse:
        """更新提示词(仅属主或管理员; 内置不可改)"""
        prompt = await self._get_owned(prompt_id, user_id, is_admin)
        if prompt.is_builtin:
            raise BusinessError("内置提示词不可修改")
        if prompt.owner_user_id != user_id and not is_admin:
            raise BusinessError("仅创建者或管理员可修改该提示词")
        if req.name is not None:
            prompt.name = req.name
        if req.description is not None:
            prompt.description = req.description
        if req.content is not None:
            prompt.content = req.content
        if req.is_public is not None:
            prompt.is_public = req.is_public
        prompt = await self.prompt_dao.update(prompt)
        return AgentPromptResponse.model_validate(prompt, from_attributes=True)

    async def delete(self, prompt_id: str, user_id: str, is_admin: bool = False) -> None:
        """删除提示词(仅属主或管理员; 内置不可删)"""
        prompt = await self._get_owned(prompt_id, user_id, is_admin)
        if prompt.is_builtin:
            raise BusinessError("内置提示词不可删除")
        if prompt.owner_user_id != user_id and not is_admin:
            raise BusinessError("仅创建者或管理员可删除该提示词")
        await self.prompt_dao.delete(prompt)
