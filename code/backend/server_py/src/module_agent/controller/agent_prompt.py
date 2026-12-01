"""提示词库控制器: /agent/prompts CRUD

- 列表/创建登录即可(个人数据隔离, 公开条目合并可见)
- 修改/删除按属主或 agent:manage 管理员
"""

from fastapi import APIRouter, Depends, Query

from common.utils.db.schema.pagination import PaginationParams, PaginationResponse
from module_agent.config.server import module_app
from module_agent.dependencies.agent import get_agent_service
from module_agent.do.prompt import AgentPromptCreate, AgentPromptResponse, AgentPromptUpdate
from module_agent.service.prompt import AgentPromptService
from module_authorization.dependencies.auth import get_current_user_id
from module_authorization.dependencies.permission import check_permission

router = APIRouter()


def get_prompt_service() -> AgentPromptService:
    """提示词服务依赖"""
    return AgentPromptService()


@router.get("/prompts", summary="提示词列表", response_model=PaginationResponse)
async def list_prompts(
    pagination: PaginationParams = Depends(),
    scope: str = Query("mine", description="mine=本人+公开合并; public=仅公开"),
    keyword: str = Query("", description="按名称/描述模糊搜索"),
    current_user_id: str = Depends(get_current_user_id),
    service: AgentPromptService = Depends(get_prompt_service),
) -> PaginationResponse:
    """提示词分页列表"""
    return await service.list_page(current_user_id, pagination, scope, keyword)


@router.post("/prompts", summary="创建提示词", response_model=AgentPromptResponse)
async def create_prompt(
    req: AgentPromptCreate,
    current_user_id: str = Depends(get_current_user_id),
    service: AgentPromptService = Depends(get_prompt_service),
) -> AgentPromptResponse:
    """创建提示词(登录即可)"""
    return await service.create(current_user_id, req)


@router.put("/prompts/{prompt_id}", summary="更新提示词", response_model=AgentPromptResponse)
async def update_prompt(
    prompt_id: str,
    req: AgentPromptUpdate,
    current_user_id: str = Depends(get_current_user_id),
    service: AgentPromptService = Depends(get_prompt_service),
) -> AgentPromptResponse:
    """更新提示词(属主或管理员; 内置不可改)"""
    is_admin = await check_permission(current_user_id, "agent", "manage", "update")
    return await service.update(prompt_id, current_user_id, req, is_admin)


@router.delete("/prompts/{prompt_id}", summary="删除提示词")
async def delete_prompt(
    prompt_id: str,
    current_user_id: str = Depends(get_current_user_id),
    service: AgentPromptService = Depends(get_prompt_service),
) -> dict:
    """删除提示词(属主或管理员; 内置不可删)"""
    is_admin = await check_permission(current_user_id, "agent", "manage", "delete")
    await service.delete(prompt_id, current_user_id, is_admin)
    return {"detail": "已删除"}


# 注册路由(挂在 /agent 前缀下)
module_app.include_router(router, tags=["提示词库"])
