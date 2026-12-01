"""生活三件套表模型: 博客/日程/记账

设计约定(与主流应用一致):
- 博客: 个人创作, 可"发布"到公开广场(is_public 语义 = 已发布)
- 日程/记账: 纯个人数据, 无公开概念
"""

from sqlmodel import Field, SQLModel, JSON, Column
from uuid import uuid4
from datetime import datetime, timezone


# ==================================== 博客 ====================================


class LifeBlogPost(SQLModel, table=True):
    """博客文章"""

    __tablename__ = "life_blog_post"

    id: str = Field(
        default_factory=lambda: uuid4().hex,
        primary_key=True,
        index=True,
        description="唯一标识符",
    )
    title: str = Field(..., max_length=200, index=True, description="标题")
    summary: str = Field(default="", max_length=500, description="摘要")
    content_md: str = Field(default="", description="正文(Markdown)")
    tags: list[str] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False),
        description="标签列表",
    )
    owner_user_id: str = Field(..., max_length=50, index=True, description="属主用户ID")
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="创建时间",
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="最后更新时间",
    )


# ==================================== 日程 ====================================


class LifeScheduleEvent(SQLModel, table=True):
    """日程事件(纯个人数据)"""

    __tablename__ = "life_schedule_event"

    id: str = Field(
        default_factory=lambda: uuid4().hex,
        primary_key=True,
        index=True,
        description="唯一标识符",
    )
    title: str = Field(..., max_length=200, description="标题")
    note: str = Field(default="", max_length=2000, description="备注")
    event_date: str = Field(..., max_length=10, index=True, description="日期 YYYY-MM-DD")
    start_time: str | None = Field(default=None, max_length=5, description="开始时间 HH:MM")
    end_time: str | None = Field(default=None, max_length=5, description="结束时间 HH:MM")
    owner_user_id: str = Field(..., max_length=50, index=True, description="属主用户ID")
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="创建时间",
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="最后更新时间",
    )


# ==================================== 记账 ====================================


class LifeAccountRecord(SQLModel, table=True):
    """记账流水(纯个人数据)"""

    __tablename__ = "life_account_record"

    id: str = Field(
        default_factory=lambda: uuid4().hex,
        primary_key=True,
        index=True,
        description="唯一标识符",
    )
    kind: str = Field(..., max_length=10, description="类型: income/expense")
    category: str = Field(default="其他", max_length=50, description="类别(餐饮/交通/工资等)")
    amount: float = Field(..., description="金额(元, 正数)")
    note: str = Field(default="", max_length=500, description="备注")
    occurred_date: str = Field(..., max_length=10, index=True, description="发生日期 YYYY-MM-DD")
    owner_user_id: str = Field(..., max_length=50, index=True, description="属主用户ID")
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="创建时间",
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="最后更新时间",
    )
