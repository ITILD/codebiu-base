"""默认普通用户引导(配置驱动)

用途: 新环境初始化时按 config.dev.yaml 的 default_users 创建普通用户, 免去手工注册。
- 幂等: 用户名已存在则跳过(不重置密码/资料), 重启无副作用
- 角色: 绑定内置 user 角色(普通用户), 不会获得管理员权限
- 密码: 仅用于创建; 入库前由 UserService 哈希

配置示例:
    default_users:
      - username: alice
        email: alice@example.com
        nickname: Alice
        password: "change-me"
"""

import logging

from common.config.index import conf

logger = logging.getLogger(__name__)


async def ensure_default_users() -> None:
    """按配置幂等创建默认普通用户(建表后启动钩子调用)"""
    raw = conf.get("default_users", []) or []
    if not isinstance(raw, (list, tuple)) or not raw:
        return

    # 延迟导入避免循环依赖
    from common.utils.security.password import hash_password
    from module_authorization.dao.user import UserDao
    from module_authorization.dependencies.permission import sync_default_user_roles
    from module_authorization.do.user import UserCreate

    user_dao = UserDao()
    created = 0
    for item in raw:
        if not isinstance(item, dict):
            logger.warning("default_users 条目格式错误(应为对象), 跳过: %r", item)
            continue
        username = str(item.get("username") or "").strip()
        password = str(item.get("password") or "")
        if not username or not password:
            logger.warning("default_users 缺少 username/password, 跳过: %s", username or "<空>")
            continue
        try:
            if await user_dao.get_by_username(username) is not None:
                continue
            user = await user_dao.add(
                UserCreate(
                    username=username,
                    password=hash_password(password),
                    email=str(item.get("email") or "").strip() or None,
                    nickname=str(item.get("nickname") or "").strip() or None,
                    is_active=True,
                )
            )
            # 显式绑定普通用户角色(不走"首个用户自动管理员"逻辑)
            await sync_default_user_roles(user.id, False)
            created += 1
        except Exception as e:  # 单个用户失败不影响启动与其他用户
            logger.warning("默认用户 %s 创建失败: %s", username, e)
    if created:
        logger.info("已按配置创建 %d 个默认普通用户", created)
