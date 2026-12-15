"""生活三件套表模型: 博客/日程/记账 + 共享群组 + 邀请链接

设计约定:
- 博客: 个人创作, 可"发布"到公开广场(is_public = 已发布)
- 日程/记账: 默认纯个人数据; 写入群组(group_id)后按群组模块开关共享
- 隐秘(is_private): 仅本人可见, 不进入公开广场、不进入群组、不参与群组统计
- 群组: 多人共享空间; 群主可开启/关闭 博客/日程/记账 三个共享模块(默认只开博客)
- 邀请: 搜索用户后生成有时效的链接(默认 7 天), 对方点击后确认是否加入
"""

from sqlmodel import Field, SQLModel, JSON, Column, UniqueConstraint
from uuid import uuid4
from datetime import datetime, timezone


# ==================================== 群组 ====================================


class LifeGroup(SQLModel, table=True):
    """共享群组(家庭/伴侣/朋友合账等)"""

    __tablename__ = "life_group"

    id: str = Field(
        default_factory=lambda: uuid4().hex,
        primary_key=True,
        index=True,
        description="唯一标识符",
    )
    name: str = Field(..., max_length=100, description="群组名称")
    owner_user_id: str = Field(..., max_length=50, index=True, description="群主用户ID")
    # 共享模块开关: 新建群组默认只共享博客; 历史群组由迁移置为全开
    share_blog: bool = Field(default=True, description="是否共享博客")
    share_schedule: bool = Field(default=False, description="是否共享日程")
    share_account: bool = Field(default=False, description="是否共享记账")
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="创建时间",
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="最后更新时间",
    )


class LifeGroupMember(SQLModel, table=True):
    """群组成员(群主 role=owner, 其余 role=member)"""

    __tablename__ = "life_group_member"
    __table_args__ = (
        UniqueConstraint("group_id", "user_id", name="uq_life_group_member"),
    )

    id: str = Field(
        default_factory=lambda: uuid4().hex,
        primary_key=True,
        index=True,
        description="唯一标识符",
    )
    group_id: str = Field(..., max_length=32, index=True, description="群组ID")
    user_id: str = Field(..., max_length=50, index=True, description="成员用户ID")
    role: str = Field(default="member", max_length=10, description="owner/member")
    joined_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="加入时间",
    )


class LifeGroupInvite(SQLModel, table=True):
    """群组邀请链接(指定受邀用户, 默认 7 天有效)"""

    __tablename__ = "life_group_invite"

    id: str = Field(
        default_factory=lambda: uuid4().hex,
        primary_key=True,
        index=True,
        description="唯一标识符",
    )
    group_id: str = Field(..., max_length=32, index=True, description="群组ID")
    inviter_user_id: str = Field(..., max_length=50, index=True, description="邀请人用户ID")
    invitee_user_id: str = Field(..., max_length=50, index=True, description="受邀用户ID")
    token: str = Field(
        ..., max_length=80, index=True, unique=True, description="邀请令牌(链接参数)"
    )
    status: str = Field(
        default="pending", max_length=12, index=True, description="pending/accepted/declined/revoked"
    )
    expires_at: datetime = Field(..., description="过期时间")
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="创建时间",
    )
    accepted_at: datetime | None = Field(default=None, description="接受时间")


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
    content_md: str = Field(
        default="",
        description="正文(Markdown)——存量字段: 正文已落知识库文件(REQ-023), 新文章不再写入, 懒迁移后清空",
    )
    # ===== REQ-023: 正文落知识库(默认博客知识库, RustFS 经 module_file) =====
    document_id: str | None = Field(
        default=None, max_length=50, index=True,
        description="正文文件的知识库文档ID(project_document.id); NULL=存量未迁移",
    )
    project_id: str | None = Field(
        default=None, max_length=50, index=True,
        description="正文文件当前所属知识库ID(冗余自 project_document.project_id)",
    )
    excerpt: str = Field(
        default="", max_length=500, description="正文摘要(保存时截取, 列表卡片用, 正文离开 DB 后的展示兜底)"
    )
    image_refs: str = Field(
        default="", description="正文引用的博客图片 entry_id(空白分隔); 图片可见性查询依据(REQ-022 §3 口径延续)"
    )
    tags: list[str] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False),
        description="标签列表",
    )
    owner_user_id: str = Field(..., max_length=50, index=True, description="属主用户ID")
    group_id: str | None = Field(
        default=None, max_length=32, index=True, description="共享群组ID(空=仅自己)"
    )
    is_public: bool = Field(default=False, description="是否发布到公开广场")
    is_private: bool = Field(default=False, description="隐秘: 仅本人可见, 不公开/不共享")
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
    """日程事件(默认个人; group_id 非空且群组开启日程共享时对群组可见)"""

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
    group_id: str | None = Field(
        default=None, max_length=32, index=True, description="共享群组ID(空=仅自己)"
    )
    is_private: bool = Field(default=False, description="隐秘: 仅本人可见, 不共享")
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
    """记账流水(默认个人; group_id 非空且群组开启记账共享时对群组可见)"""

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
    group_id: str | None = Field(
        default=None, max_length=32, index=True, description="共享群组ID(空=仅自己)"
    )
    is_private: bool = Field(default=False, description="隐秘: 仅本人可见, 不共享")
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="创建时间",
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="最后更新时间",
    )
