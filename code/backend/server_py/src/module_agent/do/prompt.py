"""智能体提示词库 agent_prompt 表模型与请求/响应体定义"""

from sqlmodel import Field, SQLModel
from uuid import uuid4
from datetime import datetime, timezone


class AgentPrompt(SQLModel, table=True):
    """提示词数据库模型"""

    __tablename__ = "agent_prompt"

    id: str = Field(
        default_factory=lambda: uuid4().hex,
        primary_key=True,
        index=True,
        description="唯一标识符",
    )
    name: str = Field(..., max_length=100, index=True, description="名称")
    description: str = Field(default="", max_length=500, description="描述")
    content: str = Field(..., description="提示词正文")
    owner_user_id: str = Field(..., max_length=50, index=True, description="创建者用户ID")
    is_public: bool = Field(default=False, description="是否公开(公开对所有用户可见可引用)")
    is_builtin: bool = Field(default=False, description="是否内置(内置不可改删)")
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="创建时间",
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="最后更新时间",
    )


class AgentPromptCreate(SQLModel):
    """创建提示词的请求模型"""

    name: str = Field(..., min_length=1, max_length=100, description="名称")
    description: str = Field(default="", max_length=500, description="描述")
    content: str = Field(..., min_length=1, description="提示词正文")
    is_public: bool = Field(default=False, description="是否公开")


class AgentPromptUpdate(SQLModel):
    """更新提示词的请求模型(部分字段)"""

    name: str | None = Field(default=None, min_length=1, max_length=100, description="名称")
    description: str | None = Field(default=None, max_length=500, description="描述")
    content: str | None = Field(default=None, min_length=1, description="提示词正文")
    is_public: bool | None = Field(default=None, description="是否公开")


class AgentPromptResponse(SQLModel):
    """提示词响应模型"""

    id: str = Field(..., description="唯一标识符")
    name: str = Field(..., description="名称")
    description: str = Field(default="", description="描述")
    content: str = Field(..., description="提示词正文")
    owner_user_id: str = Field(..., description="创建者用户ID")
    is_public: bool = Field(default=False, description="是否公开")
    is_builtin: bool = Field(default=False, description="是否内置")
    created_at: datetime = Field(..., description="创建时间")
    updated_at: datetime = Field(..., description="最后更新时间")
