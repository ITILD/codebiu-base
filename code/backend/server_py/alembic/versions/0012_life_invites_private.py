"""生活共享升级: 邀请链接 + 群组模块开关 + 隐秘内容

Revision ID: 0012_life_invites_private
Revises: 0011_life_groups
Create Date: 2026-12-02

变更:
- 新增 life_group_invite: 指定受邀用户、令牌、过期时间(默认 7 天)
- life_group 增加 share_blog/share_schedule/share_account:
  历史群组统一置为 true(全选); 新建群组由 ORM 默认只开博客
- 三件套增加 is_private: 仅本人可见, 不公开、不共享、不参与群组统计
- 移除 life_group.invite_code(旧的邀请码机制)
  说明: 本次仅置为可空并停用, 不直接删列, 保证滚动发布期间旧进程不报错;
        确认稳定后可另起迁移清理
"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0012_life_invites_private"
down_revision = "0011_life_groups"
branch_labels = None
depends_on = None

_GROUP_MODULES = (
    ("share_blog", "共享博客"),
    ("share_schedule", "共享日程"),
    ("share_account", "共享记账"),
)
_PRIVATE_TABLES = ("life_blog_post", "life_schedule_event", "life_account_record")


def _has_table(table_name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(table_name)


def _has_column(table_name: str, column_name: str) -> bool:
    if not _has_table(table_name):
        return False
    return any(
        c["name"] == column_name
        for c in sa.inspect(op.get_bind()).get_columns(table_name)
    )


def upgrade() -> None:
    # ---------- 邀请链接 ----------
    if not _has_table("life_group_invite"):
        op.create_table(
            "life_group_invite",
            sa.Column("id", sa.String(32), primary_key=True),
            sa.Column("group_id", sa.String(32), nullable=False, comment="群组ID"),
            sa.Column("inviter_user_id", sa.String(50), nullable=False, comment="邀请人用户ID"),
            sa.Column("invitee_user_id", sa.String(50), nullable=False, comment="受邀用户ID"),
            sa.Column("token", sa.String(80), nullable=False, comment="邀请令牌"),
            sa.Column(
                "status", sa.String(12), nullable=False, server_default="pending",
                comment="pending/accepted/declined/revoked",
            ),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False, comment="过期时间"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, comment="创建时间"),
            sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True, comment="接受时间"),
        )
        op.create_index("ix_life_group_invite_group_id", "life_group_invite", ["group_id"])
        op.create_index("ix_life_group_invite_inviter_user_id", "life_group_invite", ["inviter_user_id"])
        op.create_index("ix_life_group_invite_invitee_user_id", "life_group_invite", ["invitee_user_id"])
        op.create_index("ix_life_group_invite_token", "life_group_invite", ["token"], unique=True)
        op.create_index("ix_life_group_invite_status", "life_group_invite", ["status"])
        print("[0012] 已创建表 life_group_invite")
    else:
        print("[0012] 表 life_group_invite 已存在, 跳过")

    # ---------- 群组模块开关(历史群组全开) ----------
    for column, comment in _GROUP_MODULES:
        if _has_column("life_group", column):
            print(f"[0012] 列 life_group.{column} 已存在, 跳过")
            continue
        op.add_column(
            "life_group",
            sa.Column(column, sa.Boolean(), nullable=False, server_default=sa.text("true"), comment=comment),
        )
        # 只用于历史数据回填; 之后新建群组以 ORM 默认值为准(博客开, 其余关)
        try:
            op.alter_column("life_group", column, server_default=None)
        except Exception:
            pass
        print(f"[0012] 已添加列 life_group.{column}(历史群组=true)")

    # ---------- 隐秘内容 ----------
    for table in _PRIVATE_TABLES:
        if _has_column(table, "is_private"):
            print(f"[0012] 列 {table}.is_private 已存在, 跳过")
            continue
        op.add_column(
            table,
            sa.Column(
                "is_private", sa.Boolean(), nullable=False, server_default=sa.text("false"),
                comment="隐秘: 仅本人可见",
            ),
        )
        try:
            op.alter_column(table, "is_private", server_default=None)
        except Exception:
            pass
        print(f"[0012] 已添加列 {table}.is_private")

    # ---------- 停用旧邀请码(保留列, 滚动发布期间兼容旧进程) ----------
    if _has_column("life_group", "invite_code"):
        try:
            op.alter_column(
                "life_group",
                "invite_code",
                existing_type=sa.String(16),
                nullable=True,
                comment="邀请码(旧版, 已停用, 可空)",
            )
            print("[0012] 已将 life_group.invite_code 置为可空并停用")
        except Exception as exc:
            print(f"[0012] 调整 life_group.invite_code 失败(可忽略): {exc}")


def downgrade() -> None:
    for table in _PRIVATE_TABLES:
        if _has_column(table, "is_private"):
            op.drop_column(table, "is_private")

    for column, _comment in _GROUP_MODULES:
        if _has_column("life_group", column):
            op.drop_column("life_group", column)

    if _has_table("life_group_invite"):
        for index in (
            "ix_life_group_invite_group_id",
            "ix_life_group_invite_inviter_user_id",
            "ix_life_group_invite_invitee_user_id",
            "ix_life_group_invite_token",
            "ix_life_group_invite_status",
        ):
            try:
                op.drop_index(index, table_name="life_group_invite")
            except Exception:
                pass
        op.drop_table("life_group_invite")
