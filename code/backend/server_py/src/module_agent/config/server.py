"""智能体模块服务器装配(REQ-013/REQ-018)

- 装配模式与既有模块一致: 先定义子应用并挂载, controller 自行 import
  module_app 挂载路由(本文件只触发导入, 不引用 controller 符号, 避免循环导入)
- 注册 init 钩子: 启动时同步内置 Skill 资产(W-8 代码为源只读同步)
"""

from common.config.lifespan import register_init_hook
from common.config.server import app
from common.utils.fastapi_ex.exceptions import BizFastAPI

module_app = BizFastAPI()

app.mount("/agent", module_app)

# 触发 controller 挂载与权限声明(必须在 module_app 定义之后导入)
from module_agent.config import permissions  # noqa: F401, E402 (导入即注册权限声明)
from module_agent.controller import agent as agent_controller  # noqa: F401, E402 (自挂载)
from module_agent.controller import skill as skill_controller  # noqa: F401, E402 (自挂载)


@register_init_hook
async def _ensure_runtime_columns() -> None:
    """存量表补列: agent_agent.default_runtime / runtimes(运行时层, 幂等;
    create_all 不为旧表加列)"""
    from common.config.db import db_manager

    if db_manager.db_rel is None:
        return
    from sqlalchemy import inspect, text

    engine = db_manager.db_rel.engine
    async with engine.begin() as conn:
        cols = await conn.run_sync(
            lambda sc: {c["name"] for c in inspect(sc).get_columns("agent_agent")}
        )
        if "default_runtime" not in cols:
            await conn.execute(
                text("ALTER TABLE agent_agent "
                     "ADD COLUMN default_runtime VARCHAR(20) DEFAULT NULL")
            )
        if "runtimes" not in cols:
            await conn.execute(
                text("ALTER TABLE agent_agent ADD COLUMN runtimes JSONB DEFAULT NULL")
            )
        import logging

        logging.getLogger(__name__).info("agent_agent 运行时列已就绪")


@register_init_hook
async def _sync_skill_assets() -> None:
    """建表后同步内置 Skill 清单到 ai_skill/ai_skill_version(幂等, 失败仅告警);
    恢复已发布的自定义 prompt Skill 注册(REQ-018 批次 2);
    并幂等播种内置双 Agent(存在则按代码刷新名称/描述/技能名单, REQ-018 键升级)"""
    from module_agent.service.agent import AgentService

    try:
        from module_agent.service.skill_asset import sync_builtin_skills

        await sync_builtin_skills()
    except Exception as e:  # 同步失败不阻断启动(下次启动重试)
        import logging

        logging.getLogger(__name__).warning("Skill 资产同步失败(忽略): %s", e)
    try:
        from module_agent.service.prompt_skill import restore_custom_prompt_skills

        await restore_custom_prompt_skills()
    except Exception as e:
        import logging

        logging.getLogger(__name__).warning("自定义 Skill 恢复失败(忽略): %s", e)
    try:
        from module_agent.service.skill_hub import discover_local_packages

        # 社区包发现源加载(幂等, REQ-018 标准 skill 集成):
        # temp_source/skills/ 为用户自管理目录, 放置含 SKILL.md 的包即被加载
        await discover_local_packages()
    except Exception as e:
        import logging

        logging.getLogger(__name__).warning("社区包发现源加载失败(忽略): %s", e)
    try:
        from module_agent.service.skill_hub import restore_skill_hub_packages

        await restore_skill_hub_packages()
    except Exception as e:
        import logging

        logging.getLogger(__name__).warning("Skill Hub 包恢复失败(忽略): %s", e)
    try:
        from module_agent.service.mcp_adapter import restore_mcp_servers

        await restore_mcp_servers()
    except Exception as e:
        import logging

        logging.getLogger(__name__).warning("MCP tools 恢复失败(忽略): %s", e)
    await AgentService().seed_builtin_agents()
    # REQ-019 模式即 Agent: 播种内置对话 Agent(builtin_fast/builtin_thinking),
    # chat_modes 以代码 Manifest 为源只读同步
    await AgentService().seed_builtin_chat_agents()
