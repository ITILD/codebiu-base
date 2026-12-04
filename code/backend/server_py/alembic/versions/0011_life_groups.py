"""生活共享群组: 群组/成员表 + 三件套 group_id

Revision ID: 0011_life_groups
Revises: 0010_life_personal_scope
Create Date: 2026-12-02

设计:
- life_group / life_group_member: 多人共享空间与成员关系
- life_blog_post / life_schedule_event / life_account_record 增加可空 group_id:
  为空 = 仅个人可见; 非空 = 群组内共享(记录仍归属创建者)
"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0011_life_groups"
down_revision = "0010_life_personal_scope"
branch_labels = None
depends_on = None

_GROUP_ID_TABLES = ("life_blog_post", "life_schedule_event", "life_account_record")


def _has_table(table_name: str) -> bool:
    """表是否存在"""
    return sa.inspect(op.get_bind()).has_table(table_name)


def _has_column(table_name: str, column_name: str) -> bool:
    """列是否存在"""
    if not _has_table(table_name):
        return False
    return any(
        c["name"] == column_name
        for c in sa.inspect(op.get_bind()).get_columns(table_name)
    )


def upgrade() -> None:
    if not _has_table("life_group"):
        op.create_table(
            "life_group",
            sa.Column("id", sa.String(32), primary_key=True),
            sa.Column("name", sa.String(100), nullable=False, comment="群组名称"),
            sa.Column("owner_user_id", sa.String(50), nullable=False, comment="群主用户ID"),
            sa.Column("invite_code", sa.String(16), nullable=False, comment="邀请码"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, comment="最后更新时间"),
            sa.UniqueConstraint("invite_code", name="uq_life_group_invite_code"),
            comment="生活三件套-共享群组",
        )
        op.create_index("ix_life_group_owner_user_id", "life_group", ["owner_user_id"])
        op.create_index("ix_life_group_invite_code", "life_group", ["invite_code"])
        print("[0011] 已创建表 life_group")
    else:
        print("[0011] 表 life_group 已存在, 跳过")

    if not _has_table("life_group_member"):
        op.create_table(
            "life_group_member",
            sa.Column("id", sa.String(32), primary_key=True),
            sa.Column("group_id", sa.String(32), nullable=False, comment="群组ID"),
            sa.Column("user_id", sa.String(50), nullable=False, comment="成员用户ID"),
            sa.Column("role", sa.String(10), nullable=False, server_default="member", comment="owner/member"),
            sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False, comment="加入时间"),
            sa.UniqueConstraint("group_id", "user_id", name="uq_life_group_member"),
            comment="生活三件套-群组成员",
        )
        op.create_index("ix_life_group_member_group_id", "life_group_member", ["group_id"])
        op.create_index("ix_life_group_member_user_id", "life_group_member", ["user_id"])
        print("[0011] 已创建表 life_group_member")
    else:
        print("[0011] 表 life_group_member 已存在, 跳过")

    for table in _GROUP_ID_TABLES:
        if _has_column(table, "group_id"):
            print(f"[0011] 列 {table}.group_id 已存在, 跳过")
            continue
        op.add_column(
            table,
            sa.Column(
                "group_id",
                sa.String(32),
                nullable=True,
                comment="共享群组ID(空=仅个人可见)",
            ),
        )
        op.create_index(f"ix_{table}_group_id", table, ["group_id"])
        print(f"[0011] 已添加列 {table}.group_id")


def downgrade() -> None:
    for table in _GROUP_ID_TABLES:
        if _has_column(table, "group_id"):
            try:
                op.drop_index(f"ix_{table}_group_id", table_name=table)
            except Exception:
                pass
            op.drop_column(table, "group_id")
    if _has_table("life_group_member"):
        op.drop_table("life_group_member")
    if _has_table("life_group"):
        op.drop_table("life_group")
