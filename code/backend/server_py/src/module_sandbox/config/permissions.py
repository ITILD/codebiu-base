"""沙箱模块权限声明(FEAT-SANDBOX-001)

sandbox 域节点(无独立前端页面, 全部为功能级权限, 默认不授予):
- sandbox:session:read   会话/工作区/文件查询与状态
- sandbox:session:write  创建/关闭会话, 投放文件
- sandbox:session:exec   执行脚本/命令(含一次性执行与探测)

AI 对话内的代码执行不检查本域权限(走 agent/rag 对话授权链), 本域面向非 AI 的直接调用与运维。
"""

from module_authorization.config.registry import (
    ModulePermissionDefine,
    PermNode,
    permission_registry,
)

SANDBOX_DEFINE = ModulePermissionDefine(
    module="sandbox",
    name="沙箱执行",
    icon="Box",
    order_num=36,
    description="通用沙箱: 文件+脚本交给隔离工作区执行, 支持会话续跑与变更文件回读",
    nodes=[
        PermNode(
            name="沙箱会话",
            code="sandbox:session",
            menu_type="F",
            order_num=1,
            children=[
                PermNode(name="查询", code="sandbox:session:read", menu_type="F"),
                PermNode(name="写入", code="sandbox:session:write", menu_type="F"),
                PermNode(name="执行", code="sandbox:session:exec", menu_type="F"),
            ],
        ),
    ],
    default_policies=[],
)

permission_registry.register(SANDBOX_DEFINE)
