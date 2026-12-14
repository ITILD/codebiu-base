"""沙箱模块装配(FEAT-SANDBOX-001)

- 挂载暴露通道 `/sandbox`(通用能力, 非 AI 专用): 会话/文件/执行/状态
- 启动钩子: 清理残留工作区 + 打印生效后端 + 拉起闲置会话回收协程
"""

import asyncio
import logging

from common.config.lifespan import register_init_hook
from common.config.server import app
from common.utils.fastapi_ex.exceptions import BizFastAPI

module_app = BizFastAPI()

app.mount("/sandbox", module_app)

# 触发 controller 挂载与权限声明(必须在 module_app 定义之后导入)
from module_sandbox.config import permissions  # noqa: F401, E402
from module_sandbox.controller import sandbox as sandbox_controller  # noqa: F401, E402

logger = logging.getLogger(__name__)


@register_init_hook
async def _init_sandbox() -> None:
    """清理残留工作区 + 打印生效后端 + 启动闲置会话回收"""
    from module_sandbox.service.manager import get_manager, reaper_loop

    try:
        await get_manager().startup()
    except Exception as e:  # 探测失败不阻断启动
        logger.warning("沙箱初始化失败(忽略): %s", e)
    asyncio.create_task(reaper_loop())
