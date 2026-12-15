"""生活三件套模块服务器装配(博客/日程/记账)

- 装配模式与既有模块一致: 先定义子应用并挂载, controller 自行 import
  module_app 挂载路由(本文件只触发导入, 不引用 controller 符号, 避免循环导入)
- 存量表补列: life_blog_post 的知识库关联列(REQ-023, 幂等; create_all 不为旧表加列)
"""

import logging

from sqlalchemy import inspect, text

from common.config.db import db_manager
from common.config.lifespan import register_init_hook
from common.config.server import app
from common.utils.fastapi_ex.exceptions import BizFastAPI

logger = logging.getLogger(__name__)

module_app = BizFastAPI()

app.mount("/life", module_app)

# 触发 controller 挂载(必须在 module_app 定义之后导入)
from module_life.controller import (  # noqa: F401, E402 (自挂载)
    blog,
    blog_ai,
    schedule,
    account,
    baby_name,
    group,
)

# life_blog_post 补列定义: 列名 → DDL(REQ-023 博客正文落知识库)
_BLOG_COLUMNS: dict[str, str] = {
    "document_id": "VARCHAR(50) DEFAULT NULL",
    "project_id": "VARCHAR(50) DEFAULT NULL",
    "excerpt": "VARCHAR(500) NOT NULL DEFAULT ''",
    "image_refs": "TEXT NOT NULL DEFAULT ''",
}


@register_init_hook
async def ensure_life_blog_library_columns():
    """存量表补列: life_blog_post.document_id / project_id / excerpt / image_refs(幂等)"""
    if db_manager.db_rel is None:
        return
    engine = db_manager.db_rel.engine
    async with engine.begin() as conn:
        cols = await conn.run_sync(
            lambda sc: {c["name"] for c in inspect(sc).get_columns("life_blog_post")}
        )
        if not cols:
            return
        for name, ddl in _BLOG_COLUMNS.items():
            if name in cols:
                continue
            await conn.execute(text(f"ALTER TABLE life_blog_post ADD COLUMN {name} {ddl}"))
            logger.info(f"life_blog_post.{name} 列已补齐(REQ-023)")
        for name in ("document_id", "project_id"):
            await conn.execute(
                text(f"CREATE INDEX IF NOT EXISTS ix_life_blog_post_{name} ON life_blog_post ({name})")
            )
