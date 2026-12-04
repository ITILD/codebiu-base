"""数据库连接门面: 业务代码 `from common.config.db import DaoRel, db_vector` 用法完全不变。

关键设计:
- 导出对象身份恒定(代理), 实现按"调用时"从 runtime.db_manager 解析
  → 动态配置刷新/连接重建后, 存量 DAO/Service 无需任何改动
- 连接装配分段: start_rel()(yaml 引导, 先于动态配置) / start_from_settings()(动态配置)
- 修复原实现"import 期 start()"的副作用(测试/Celery worker/惰性启动的最大障碍)
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from common.runtime import AttrDict, runtime
from common.utils.db.db_factory import DBFactory
from common.utils.db.do.db_config import DBConfigFactory, DBConfig
from common.utils.db.session.interface.db_relational_interface import (
    DBRelationInterface,
)
from common.utils.db.session.interface.db_vector_interface import DBVectorInterface
from common.utils.db.session.interface.db_cache_interface import DBCacheInterface
from common.utils.db.utils.transaction_context import (
    ServiceRel,
    TransactionalDecorator,
    after_commit,
    after_rollback,
    current_session,
    detached_context,
    in_transaction,
    transaction,
)

#
from redis.asyncio import Redis

if TYPE_CHECKING:
    from pymilvus import AsyncMilvusClient  # 仅类型检查时导入

import logging

logger = logging.getLogger(__name__)


class DatabaseManager:
    """数据库连接管理器: 分段装配(关系库=引导段; 缓存/向量=动态配置段)"""

    def __init__(self):
        self.db_rel: DBRelationInterface | None = None
        self.db_cache: DBCacheInterface | None = None
        # 向量库实现惰性创建: 首次访问 db_vector 属性时才装配实例
        self._db_vector: DBVectorInterface | None = None
        self._db_vector_config: DBConfig | None = None
        # 异步缓存数据库连接
        self.async_cache: Redis | None = None
        # 异步向量数据库连接  生命周期需要运行时获取
        self._async_vector: AsyncMilvusClient | None = None

    @property
    def async_vector(self) -> AsyncMilvusClient | None:
        """获取异步向量库连接(milvus 连接)"""
        return self._async_vector

    @property
    def db_vector(self) -> DBVectorInterface | None:
        """获取向量库实现(惰性): 未配置返回 None; 已配置时首次访问才创建实例"""
        if self._db_vector is None and self._db_vector_config is not None:
            self._db_vector = DBFactory.create_vector(self._db_vector_config)
        return self._db_vector

    def start_rel(self):
        """引导段: 关系型数据库(配置来自 yaml, 先于动态配置可用)"""
        from common.config.index import conf, is_dev

        if conf.db_rel.type:
            self.db_rel_config: DBConfig = DBConfigFactory.create(
                conf.db_rel.type, conf.db_rel
            )
            self.db_rel = DBFactory.create_rel(self.db_rel_config)
            self.db_rel.connect(is_dev)

    async def create_sys_config_table(self):
        """提前创建 sys_config 表(init_runtime 中动态配置种子/读取先于全量建表)"""
        from common.config.dynamic.do import SysConfig

        async with self.db_rel.engine.begin() as conn:
            await conn.run_sync(
                lambda sync_conn: SysConfig.__table__.create(sync_conn, checkfirst=True)
            )

    async def start_from_settings(self):
        """动态段: 缓存/向量数据库(配置来自 sys_config 动态配置)"""
        from common.config.dynamic import get_settings
        from common.config.dynamic.schemas import (
            DBCacheSettings,
            DBVectorSettings,
        )

        cache = await get_settings(DBCacheSettings)
        self.db_cache = DBFactory.create_cache(
            DBConfigFactory.create("redis", _adapt(cache))
        )
        self.db_cache.connect()
        self.async_cache = self.db_cache.async_cache

        # 仅记录配置, 实现延迟到首次访问 db_vector 属性时创建
        vector = await get_settings(DBVectorSettings)
        self._db_vector_config = DBConfigFactory.create("milvus", _adapt(vector))
        logger.info(
            "动态段数据库装配完成: "
            f"cache={'on' if self.db_cache else 'off'} "
            f"vector={'on' if self._db_vector_config else 'off'}"
        )

    async def table_create_all(self):
        """创建所有关系表与向量表(向量库连接不存在时会先建立连接)"""
        # 创建所有数据库表
        if self.db_rel:
            await self.db_rel.create_all()
        # 创建所有向量表(VectorModel(table=True) 注册的表),向量库需先建立连接
        if self.db_vector:
            if self._async_vector is None:
                # 向量库连接失败仅告警, 不拖累关系库建表与后续启动钩子
                try:
                    await self.db_vector.connect()
                    self._async_vector = self.db_vector.async_vector
                except Exception as e:
                    logger.warning(f"向量库连接失败, 跳过向量表创建: {e}")
                    return
            await self.db_vector.create_all()

    async def connect_all(self):
        """特殊的连接"""
        # 向量数据库连接
        if self.db_vector:
            # table_create_all 可能已建立连接,避免重复连接
            if self._async_vector is None:
                # 向量库连接失败仅告警: 向量功能不可用但主服务正常启动
                try:
                    await self.db_vector.connect()
                    self._async_vector = self.db_vector.async_vector
                except Exception as e:
                    logger.warning(f"向量库连接失败, 向量功能不可用(其余模块不受影响): {e}")
                    return
            await self.db_vector.load_all()

    async def shutdown(self):
        """关闭全部数据库资源(进程退出/lifespan 结束时调用)"""
        # 缓存：优先走实现自身的 disconnect，避免与 async_cache 重复关闭
        if self.db_cache is not None:
            try:
                disconnect = getattr(self.db_cache, "disconnect", None)
                if disconnect is not None:
                    await disconnect()
                elif self.async_cache is not None:
                    await self.async_cache.aclose()
            except Exception:
                logger.warning("关闭缓存连接失败", exc_info=True)
        elif self.async_cache is not None:
            try:
                await self.async_cache.aclose()
            except Exception:
                logger.warning("关闭缓存连接失败", exc_info=True)
        self.db_cache = None
        self.async_cache = None

        # 向量库：惰性实例可能未创建，但底层连接可能已建立
        if self._db_vector is not None:
            try:
                disconnect = getattr(self._db_vector, "disconnect", None)
                if disconnect is not None:
                    await disconnect()
            except Exception:
                logger.warning("关闭向量库连接失败", exc_info=True)
        elif self._async_vector is not None:
            try:
                await self._async_vector.close()
            except Exception:
                logger.warning("关闭向量库连接失败", exc_info=True)
        self._db_vector = None
        self._async_vector = None
        self._db_vector_config = None

        # 关系库：最后关闭，避免仍在执行的事务突然失去连接
        if self.db_rel is not None:
            try:
                await self.db_rel.disconnect()
            except Exception:
                logger.warning("关闭关系库连接失败", exc_info=True)
        self.db_rel = None


def _adapt(settings) -> AttrDict:
    """Pydantic 配置模型 → DBConfigFactory 兼容的属性风格 dict(剔除 None 字段)"""
    return AttrDict({k: v for k, v in settings.model_dump().items() if v is not None})


# 真实管理器单例(装配点经 manager() 获取; 业务代码一律走下方门面)
_manager = DatabaseManager()


def manager() -> DatabaseManager:
    """返回真实 DatabaseManager 实例(仅供 init_runtime 装配点使用; 业务代码勿用)"""
    return _manager


class _Facade:
    """恒定身份门面: 属性转发到 runtime.db_manager 的同名成员(调用时解析)"""

    __slots__ = ("_name",)

    def __init__(self, name: str):
        object.__setattr__(self, "_name", name)

    def _target(self):
        mgr = runtime.db_manager
        if mgr is None:
            raise RuntimeError(
                "runtime 未初始化: 请先 await init_runtime()(lifespan/worker/脚本装配点)"
            )
        name = object.__getattribute__(self, "_name")
        if name == "db_manager":  # 门面即管理器本身
            return mgr
        target = getattr(mgr, name)
        if target is None:
            raise RuntimeError(
                f"runtime.db_manager.{name} 未装配(对应数据库未启用?)"
            )
        return target

    def __getattr__(self, name):
        return getattr(self._target(), name)

    def __repr__(self) -> str:
        try:
            return repr(self._target())
        except RuntimeError:
            return f"<Facade {object.__getattribute__(self, '_name')} (未装配)>"


# 全局门面(身份恒定; from 导入拿到的永远是同一个代理对象)
db_manager = _Facade("db_manager")
db_rel = _Facade("db_rel")
db_cache = _Facade("db_cache")
async_cache = _Facade("async_cache")
db_vector = _Facade("db_vector")


class _DaoRelFacade(TransactionalDecorator):
    """@DaoRel 门面: 恒定身份, session_factory 调用时经 runtime 解析

    连接重建/动态刷新后, 已装饰的 DAO 方法自动使用新 session_factory。
    支持两种写法：
        @DaoRel
        @DaoRel(read_only=True)

    除 DAO 外也可直接装饰 service 方法：方法没有 session 参数时只建立事务上下文，
    内部所有 DAO 调用自动复用同一事务。
    """


DaoRel = _DaoRelFacade()
