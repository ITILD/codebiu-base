"""AI 模型接入模块 子应用装配: 路由挂载与模块级初始化"""

from common.config.server import app
# lib
from common.utils.fastapi_ex.exceptions import BizFastAPI
import logging
from sqlalchemy import inspect, text

from common.config.db import db_manager
from common.config.index import conf
from common.config.lifespan import register_init_hook
from module_ai.do.model_config import (
    ModelConfigCreate,
    ModelConfigUpdate,
    ModelScope,
)
from module_ai.service.model_config import ModelConfigService
from module_ai.utils.llm.types import ModelType

logger = logging.getLogger(__name__)

module_app = BizFastAPI()

app.mount("/ai", module_app)

logger.debug("ok...server module_ai服务配置")


@register_init_hook
async def ensure_model_config_scope_columns():
    """存量表补列: model_config 归属范围(scope/dept_id/is_default/display_name)与默认公共模型补全
    (create_all 不为旧表加列,幂等; 兼容旧 is_public 共享标记)"""
    if db_manager.db_rel is None:
        return
    engine = db_manager.db_rel.engine
    async with engine.begin() as conn:
        cols = await conn.run_sync(
            lambda sc: {c["name"] for c in inspect(sc).get_columns("model_config")}
        )
        if "scope" not in cols:
            await conn.execute(
                text("ALTER TABLE model_config ADD COLUMN scope VARCHAR(20) NOT NULL DEFAULT 'user'")
            )
        if "dept_id" not in cols:
            await conn.execute(
                text("ALTER TABLE model_config ADD COLUMN dept_id VARCHAR(64) NULL")
            )
        if "is_default" not in cols:
            await conn.execute(
                text("ALTER TABLE model_config ADD COLUMN is_default BOOLEAN NOT NULL DEFAULT FALSE")
            )
        if "display_name" not in cols:
            await conn.execute(
                text("ALTER TABLE model_config ADD COLUMN display_name VARCHAR(100) NULL")
            )
        if "is_active" not in cols:
            await conn.execute(
                text("ALTER TABLE model_config ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT TRUE")
            )
        # 最近校验结果列(后台自动校验回写, 前端能力标签展示)
        if "check_valid" not in cols:
            await conn.execute(
                text("ALTER TABLE model_config ADD COLUMN check_valid BOOLEAN NULL")
            )
        if "check_format" not in cols:
            await conn.execute(
                text("ALTER TABLE model_config ADD COLUMN check_format BOOLEAN NULL")
            )
        if "checked_at" not in cols:
            await conn.execute(
                text("ALTER TABLE model_config ADD COLUMN checked_at TIMESTAMP WITH TIME ZONE NULL")
            )
        # 能力测试明细列(JSON, 能力测试接口/后台校验回写)
        if "check_result" not in cols:
            await conn.execute(
                text("ALTER TABLE model_config ADD COLUMN check_result JSON NULL")
            )
        # 枚举列类型统一为 VARCHAR(存量列可能为 PG enum, 与 ORM 的 String 映射不一致会导致
        # "operator does not exist: modeltype = character varying" 比较运算符错误)
        col_types = {
            r[0]: r[1]
            for r in (
                await conn.execute(
                    text(
                        "SELECT column_name, data_type FROM information_schema.columns "
                        "WHERE table_schema = 'public' AND table_name = 'model_config' "
                        "AND column_name IN ('model_type', 'server_type')"
                    )
                )
            ).fetchall()
        }
        for col in ("model_type", "server_type"):
            if col_types.get(col) == "USER-DEFINED":
                await conn.execute(
                    text(f"ALTER TABLE model_config ALTER COLUMN {col} TYPE VARCHAR(30) USING {col}::text")
                )
                logger.info(f"model_config.{col} 已从 PG enum 迁移为 VARCHAR")
        # 遗留 enum 类型清理(列已转 VARCHAR 后不再引用; 失败不影响启动)
        try:
            await conn.execute(text("DROP TYPE IF EXISTS modeltype, modelservertype, modelscope"))
        except Exception as e:
            logger.warning(f"清理遗留 PG enum 类型失败(可忽略): {e}")
        # 旧数据迁移: 存在 is_public 时, is_public=True -> scope=public; False -> scope=user
        if "is_public" in cols:
            await conn.execute(
                text(
                    "UPDATE model_config SET scope = CASE WHEN is_public THEN 'public' ELSE 'user' END "
                    "WHERE scope = 'user' AND is_public = TRUE"
                )
            )
        logger.info("model_config 已补齐 scope/dept_id/is_default/display_name 归属字段")


# ############################# 默认公共模型启动 Seed #############################
# seed 支持的配置字段(ModelConfigCreate 模型字段的白名单, enabled 为开关不属模型字段)
_SEED_ALLOWED_FIELDS = set(ModelConfigCreate.model_fields.keys()) - {"model_type", "scope", "is_default", "is_active", "user_id"}
# 条目自身的控制字段, 不作为模型配置/附加信息入库
_SEED_META_KEYS = {"enabled", "model_type", "is_default", "scope", "is_active", "user_id"}


def _load_default_models_config() -> tuple[bool, list[dict]]:
    """
    从配置文件读取默认公共模型配置(default_models 节)
    支持两种写法:
      - 列表(推荐): reset_model: true + models: [{model_type, model, is_default, ...}, ...]
      - 旧按类型分节: chat/embeddings/... 各一个 dict(自动补 model_type)
    :return: (reset_models 总开关, 模型配置条目列表); 未配置返回 (False, [])
    :raises: 解析失败时返回 (False, []), 不抛出
    """
    if "default_models" not in conf or not conf.default_models:
        return False, []
    raw = conf.default_models
    try:
        reset_models = bool(raw.get("reset_model", raw.get("reset_models", False)))
        if "models" in raw:
            models = raw.get("models") or []
        else:
            models = [
                {**dict(v), "model_type": str(k).lower()}
                for k, v in raw.items()
                if k not in ("reset_model", "reset_models") and isinstance(v, dict)
            ]
        if not isinstance(models, list):
            logger.error("default_models.models 必须是列表, 默认公共模型 seed 已跳过")
            return False, []
        return reset_models, [dict(m) for m in models if isinstance(m, dict)]
    except Exception as e:
        logger.error(f"读取 default_models 配置失败: {e}")
        return False, []


def _build_seed_fields(section: dict) -> dict:
    """提取可入库的模型字段; 能力描述等非模型字段并入 extra 保留(不丢配置信息)"""
    fields = {k: v for k, v in section.items() if k in _SEED_ALLOWED_FIELDS}
    extra = dict(section.get("extra") or {})
    extra.update(
        {
            k: v
            for k, v in section.items()
            if k not in _SEED_ALLOWED_FIELDS and k not in _SEED_META_KEYS
        }
    )
    if extra:
        fields["extra"] = extra
    else:
        fields.pop("extra", None)
    return fields


def _group_seed_models(models: list[dict]) -> dict[str, list[dict]]:
    """按模型类型分组并校验: 每种类型有且只有一个启用模型标记 is_default

    :raises: 同类型多个默认主模型(或存在多个候选但未指定主模型)时抛出 ValueError
    """
    grouped: dict[str, list[dict]] = {}
    for section in models:
        if not section.get("enabled", False):
            continue
        type_name = str(section.get("model_type") or "").strip().lower()
        if not type_name:
            logger.warning("default_models.models 存在缺少 model_type 的条目, 已跳过")
            continue
        try:
            ModelType(type_name)
        except ValueError:
            logger.warning(f"default_models 配置节 '{type_name}' 不是合法模型类型, 已跳过")
            continue
        if not section.get("model"):
            logger.warning(f"default_models 配置节 '{type_name}' 缺少 model 字段, 已跳过")
            continue
        grouped.setdefault(type_name, []).append(section)

    for type_name, items in grouped.items():
        defaults = [s for s in items if s.get("is_default", False)]
        if len(defaults) > 1:
            msg = (
                f"default_models 中模型类型 '{type_name}' 只能指定一个 is_default=true, "
                f"实际指定了 {len(defaults)} 个"
            )
            logger.error(msg)
            raise ValueError(msg)
        if not defaults:
            if len(items) == 1:
                # 同类型仅一个模型时自动作为默认主模型
                items[0]["is_default"] = True
            else:
                msg = (
                    f"default_models 中模型类型 '{type_name}' 配置了 {len(items)} 个模型, "
                    f"但未指定 is_default=true 的主模型"
                )
                logger.error(msg)
                raise ValueError(msg)
    return grouped


async def _resolve_seed_owner_id() -> str:
    """获取 seed 公共模型的归属用户: 默认管理员账户(动态配置); 不存在时用 system 占位"""
    from module_authorization.dao.user import UserDao

    username = "admin"
    try:
        from common.config.dynamic import get_settings
        from common.config.dynamic.schemas import AdminSettings

        username = (await get_settings(AdminSettings)).username
        user = await UserDao().get_by_username(username)
        if user is not None:
            return user.id
    except Exception as e:
        logger.warning(f"查询默认管理员 '{username}' 失败, 公共模型归属使用 system 占位: {e}")
    return "system"


def _config_matches(existing, fields: dict) -> bool:
    """判断库中模型与配置是否一致(仅比较配置中显式写出的模型字段)"""
    return all(
        getattr(existing, k, None) == v
        for k, v in fields.items()
        if k in _SEED_ALLOWED_FIELDS
    )


@register_init_hook
async def ensure_voice_server_type():
    """语音/OCR 模型 server_type 归一化与本地方案下线迁移(幂等)

    - dashscope(asr/tts) -> online(在线方案归一, 原值保留在 extra.legacy_server_type)
    - sherpa/qwen/local(asr/tts) 本地推理方案已下线: 置 is_active=false 停用(行保留可溯源)
    - vad/denoise 本地前置处理能力已下线: 全部置 is_active=false
    - 必须先于 ensure_default_models 执行: seed 会比对 server_type, 若旧值未归一化
      会误判"配置不一致"导致旧默认转私有 + 重复建新默认
    """
    if db_manager.db_rel is None:
        return
    import json as _json

    engine = db_manager.db_rel.engine
    async with engine.begin() as conn:
        # 1) dashscope(asr/tts) -> online 归一化(原值记录在 extra.legacy_server_type)
        rows = (
            await conn.execute(
                text(
                    "SELECT id, server_type, extra FROM model_config "
                    "WHERE model_type IN ('asr', 'tts') AND server_type = 'dashscope'"
                )
            )
        ).fetchall()
        for row in rows:
            row_id, server_type, extra = row[0], row[1], row[2]
            if isinstance(extra, str):
                try:
                    extra = _json.loads(extra) if extra else {}
                except Exception:
                    extra = {}
            extra = dict(extra or {})
            extra["legacy_server_type"] = server_type
            await conn.execute(
                text("UPDATE model_config SET server_type = 'online', extra = CAST(:extra AS JSON) WHERE id = :id"),
                {"extra": _json.dumps(extra, ensure_ascii=False), "id": row_id},
            )
        if rows:
            logger.info(f"语音模型 server_type 已归一化: {len(rows)} 条 dashscope 记录迁移为 online")

        # 2) 本地方案(sherpa/qwen/local)已下线: asr/tts 停用, vad/denoise 全部停用
        result = await conn.execute(
            text(
                "UPDATE model_config SET is_active = FALSE "
                "WHERE is_active = TRUE AND ("
                "  (model_type IN ('asr', 'tts') AND server_type IN ('sherpa', 'qwen', 'local'))"
                "  OR model_type IN ('vad', 'denoise'))"
            )
        )
        if result.rowcount:
            logger.info(
                f"本地推理方案已下线: {result.rowcount} 条 asr/tts/vad/denoise 模型配置已停用"
                f"(本地方案行保留, 可在模型配置中改配 online 方案后重新启用)"
            )


@register_init_hook
async def decommission_lan_url_models():
    """内网地址模型下线迁移(幂等): 服务器部署在云端, 无法访问 192.168.* 内网推理服务
    (如本地 vllm 对齐/SAM3 分割); 行保留可溯源, 可在模型配置页改配云端地址后重新启用。
    必须先于 ensure_default_models 执行: 否则 seed 会按旧配置重建默认行"""
    if db_manager.db_rel is None:
        return
    engine = db_manager.db_rel.engine
    async with engine.begin() as conn:
        result = await conn.execute(
            text(
                "UPDATE model_config SET is_active = FALSE, is_default = FALSE "
                "WHERE is_active = TRUE AND url LIKE 'http://192.168.%'"
            )
        )
        if result.rowcount:
            logger.info(
                f"内网地址模型已下线: {result.rowcount} 条指向 192.168.* 的模型配置已停用"
            )


async def _seed_default_model(
    service: ModelConfigService, owner_id: str, type_name: str, section: dict
) -> None:
    """补种/同步指定类型的默认主模型(原默认配置变更时转私有保留, 再建新默认)"""
    fields = _build_seed_fields(section)
    model_type = ModelType(type_name)
    existing = await service.model_config_dao.get_default_by_type(type_name)
    if existing is None:
        create = ModelConfigCreate(
            **fields,
            model_type=model_type,
            scope=ModelScope.PUBLIC,
            is_default=True,
            is_active=True,
            user_id=owner_id,
        )
        await service.add(create)
        logger.info(f"默认公共模型[{type_name}] 已按配置创建: {create.model}")
    elif _config_matches(existing, fields):
        logger.info(f"默认公共模型[{type_name}] 与配置一致, 保持不变: {existing.model}")
    else:
        # 与配置不一致: 旧默认转为私有保留(已绑定它的用户回退新默认), 再创建新默认
        await service.model_config_dao.update(
            existing.id,
            ModelConfigUpdate(scope=ModelScope.USER, is_default=False),
        )
        create = ModelConfigCreate(
            **fields,
            model_type=model_type,
            scope=ModelScope.PUBLIC,
            is_default=True,
            is_active=True,
            user_id=owner_id,
        )
        await service.add(create)
        logger.info(
            f"默认公共模型[{type_name}] 配置变更: 原默认已转私有({existing.model}), "
            f"新默认已创建({create.model})"
        )


async def _seed_public_model(
    service: ModelConfigService, owner_id: str, type_name: str, section: dict
) -> None:
    """补种/同步同类型非默认公共模型(同 model 已存在则按配置更新)"""
    fields = _build_seed_fields(section)
    existing = await service.model_config_dao.get_public_by_type_and_model(
        type_name, section["model"]
    )
    if existing is None:
        create = ModelConfigCreate(
            **fields,
            model_type=ModelType(type_name),
            scope=ModelScope.PUBLIC,
            is_default=False,
            is_active=True,
            user_id=owner_id,
        )
        await service.add(create)
        logger.info(f"公共模型[{type_name}] 已按配置创建: {create.model}")
    elif _config_matches(existing, fields):
        logger.info(f"公共模型[{type_name}] 与配置一致, 保持不变: {existing.model}")
    else:
        await service.update(existing.id, ModelConfigUpdate(**fields))
        logger.info(f"公共模型[{type_name}] 配置变更已同步: {section['model']}")


@register_init_hook
async def ensure_default_models():
    """启动时按 config.dev.yaml default_models 补种/同步公共模型(幂等, reset_model 总开关控制)

    - reset_model=false(或缺省): 什么都不做, 库中模型配置完全保留
    - reset_model=true: 按 models 列表逐条处理(enabled=false 跳过)
      - 每种 model_type 有且只有一个 is_default=true 的主模型, 同类型可配置多个模型;
        同类型出现多个默认主模型(或未指定)时校验失败, 本次 seed 不执行
      - 默认主模型: 库中无则创建; 配置一致则保留; 不一致则旧默认转私有后新建
      - 非默认模型: 库中无则创建; 已存在且配置一致则保留; 不一致则按配置更新
    """
    reset_models, seed_models = _load_default_models_config()
    if not reset_models or not seed_models:
        return
    grouped = _group_seed_models(seed_models)
    service = ModelConfigService()
    owner_id = await _resolve_seed_owner_id()

    for type_name, items in grouped.items():
        default_item = next(s for s in items if s.get("is_default"))
        try:
            await _seed_default_model(service, owner_id, type_name, default_item)
        except Exception as e:
            logger.error(f"默认公共模型[{type_name}] seed 失败: {e}")
            continue
        for section in items:
            if section is default_item:
                continue
            try:
                await _seed_public_model(service, owner_id, type_name, section)
            except Exception as e:
                logger.error(
                    f"公共模型[{type_name}/{section.get('model')}] seed 失败: {e}"
                )