"""生活三件套公开范围收敛: 日程/记账回归纯个人数据

Revision ID: 0010_life_personal_scope
Revises: 0009_life_and_prompt
Create Date: 2026-11-29

设计变更(与主流记账/日历应用一致):
- 记账/日程无"公开"概念, 移除 is_public 列(应用层已不再写入)
- 博客保留 is_public(语义 = 已发布到公开广场)
"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0010_life_personal_scope"
down_revision = "0009_life_and_prompt"
branch_labels = None
depends_on = None

_TARGETS = ("life_schedule_event", "life_account_record")
_COLUMN = "is_public"


def _column_exists(table_name: str, column_name: str) -> bool:
    """幂等检查: 表/列不存在则跳过"""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if not inspector.has_table(table_name):
        return False
    return any(c["name"] == column_name for c in inspector.get_columns(table_name))


def upgrade() -> None:
    for table in _TARGETS:
        if _column_exists(table, _COLUMN):
            op.drop_column(table, _COLUMN)
            print(f"[0010] 已删除列 {table}.{_COLUMN}")
        else:
            print(f"[0010] 列 {table}.{_COLUMN} 不存在, 跳过")


def downgrade() -> None:
    for table in _TARGETS:
        if not _column_exists(table, _COLUMN):
            op.add_column(
                table,
                sa.Column(
                    _COLUMN,
                    sa.Boolean(),
                    nullable=False,
                    server_default=sa.text("false"),
                    comment="是否公开(已废弃, 保留仅为回滚兼容)",
                ),
            )
