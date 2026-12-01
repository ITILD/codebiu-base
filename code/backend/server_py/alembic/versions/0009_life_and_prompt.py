"""生活三件套 + 提示词库建表

Revision ID: 0009_life_and_prompt
Revises: 0008_skill_inv_agent_run
Create Date: 2026-11-29

- agent_prompt: 提示词库(agent/skill/prompt 三类能力资产之一)
- life_blog_post / life_schedule_event / life_account_record: 生活三件套
"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0009_life_and_prompt"
down_revision = "0008_skill_inv_agent_run"
branch_labels = None
depends_on = None


def _table_exists(table_name: str) -> bool:
    """幂等检查: 表已存在则跳过(本地/测试环境可能已 create_all)"""
    conn = op.get_bind()
    return sa.inspect(conn).has_table(table_name)


def upgrade() -> None:
    # ---------- 提示词库 ----------
    if not _table_exists("agent_prompt"):
        op.create_table(
            "agent_prompt",
            sa.Column("id", sa.String(32), primary_key=True),
            sa.Column("name", sa.String(100), nullable=False, index=True, comment="名称"),
            sa.Column("description", sa.String(500), nullable=False, server_default="", comment="描述"),
            sa.Column("content", sa.Text(), nullable=False, comment="提示词正文"),
            sa.Column("owner_user_id", sa.String(50), nullable=False, index=True, comment="创建者用户ID"),
            sa.Column("is_public", sa.Boolean(), nullable=False, server_default=sa.text("false"), comment="是否公开"),
            sa.Column("is_builtin", sa.Boolean(), nullable=False, server_default=sa.text("false"), comment="是否内置"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, comment="最后更新时间"),
            comment="智能体提示词库",
        )
    else:
        print("[0009] 表 agent_prompt 已存在, 跳过")

    # ---------- 生活三件套 ----------
    if not _table_exists("life_blog_post"):
        op.create_table(
            "life_blog_post",
            sa.Column("id", sa.String(32), primary_key=True),
            sa.Column("title", sa.String(200), nullable=False, index=True, comment="标题"),
            sa.Column("summary", sa.String(500), nullable=False, server_default="", comment="摘要"),
            sa.Column("content_md", sa.Text(), nullable=False, comment="正文(Markdown)"),
            sa.Column("tags", sa.JSON(), nullable=False, comment="标签列表"),
            sa.Column("owner_user_id", sa.String(50), nullable=False, index=True, comment="属主用户ID"),
            sa.Column("is_public", sa.Boolean(), nullable=False, server_default=sa.text("false"), comment="是否公开"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, comment="最后更新时间"),
            comment="生活三件套-博客",
        )
    else:
        print("[0009] 表 life_blog_post 已存在, 跳过")

    if not _table_exists("life_schedule_event"):
        op.create_table(
            "life_schedule_event",
            sa.Column("id", sa.String(32), primary_key=True),
            sa.Column("title", sa.String(200), nullable=False, comment="标题"),
            sa.Column("note", sa.String(2000), nullable=False, server_default="", comment="备注"),
            sa.Column("event_date", sa.String(10), nullable=False, index=True, comment="日期 YYYY-MM-DD"),
            sa.Column("start_time", sa.String(5), nullable=True, comment="开始时间 HH:MM"),
            sa.Column("end_time", sa.String(5), nullable=True, comment="结束时间 HH:MM"),
            sa.Column("owner_user_id", sa.String(50), nullable=False, index=True, comment="属主用户ID"),
            sa.Column("is_public", sa.Boolean(), nullable=False, server_default=sa.text("false"), comment="是否公开"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, comment="最后更新时间"),
            comment="生活三件套-日程",
        )
    else:
        print("[0009] 表 life_schedule_event 已存在, 跳过")

    if not _table_exists("life_account_record"):
        op.create_table(
            "life_account_record",
            sa.Column("id", sa.String(32), primary_key=True),
            sa.Column("kind", sa.String(10), nullable=False, comment="类型 income/expense"),
            sa.Column("category", sa.String(50), nullable=False, server_default="其他", comment="类别"),
            sa.Column("amount", sa.Float(), nullable=False, comment="金额"),
            sa.Column("note", sa.String(500), nullable=False, server_default="", comment="备注"),
            sa.Column("occurred_date", sa.String(10), nullable=False, index=True, comment="发生日期 YYYY-MM-DD"),
            sa.Column("owner_user_id", sa.String(50), nullable=False, index=True, comment="属主用户ID"),
            sa.Column("is_public", sa.Boolean(), nullable=False, server_default=sa.text("false"), comment="是否公开"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, comment="最后更新时间"),
            comment="生活三件套-记账",
        )
    else:
        print("[0009] 表 life_account_record 已存在, 跳过")


def downgrade() -> None:
    for table in ("life_account_record", "life_schedule_event", "life_blog_post", "agent_prompt"):
        if _table_exists(table):
            op.drop_table(table)
