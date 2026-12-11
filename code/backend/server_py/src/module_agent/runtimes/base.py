"""运行时层（Runtime）：动态 Agent 的思维流程与执行逻辑内核

定位（04 设计 §2.3）:
- 运行时层位于 **暴露层与能力层之间**，只对 `ai_agent` / `hybrid`（动态 Agent）生效;
  `static_agent` 是固定工作流，不绑定运行时。
- Agent 决定「是谁、用什么提示词、能碰哪些能力」; Runtime 决定「怎么想、怎么循环、
  怎么收尾」——同一个 Agent 切换 Runtime, 效果与执行流程完全不同。
- Skill 执行同样携带 Runtime 上下文（`SkillContext.runtime`），AI 类 Skill 可据此
  选择思考强度, 但 Skill 不得反向依赖具体 Runtime 实现（CA-17）。

三个内置运行时（可扩展）:
| key | 内核 | 取证循环 | 复核 | 定位 |
|---|---|---|---|---|
| fast | direct | 否 | 0 | 固定检索 + 直答 |
| thinking | react | 有界 ReAct | 0 | 多轮取证 + 精排融合 |
| expert | expert | 有界 ReAct | ≥1 | 长思考 + 自检补证 |
"""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

ThinkLevel = Literal["off", "low", "high"]


class RuntimeKey(StrEnum):
    """运行时键（对外稳定标识）"""

    FAST = "fast"
    THINKING = "thinking"
    EXPERT = "expert"


class RuntimeKernel(StrEnum):
    """执行内核：决定循环形态与复核策略"""

    DIRECT = "direct"    # 单轮直答，不进工具循环
    REACT = "react"      # 有界 ReAct 取证循环
    EXPERT = "expert"    # 有界 ReAct + 自检补证（长思考检查）


class RuntimeSpec(BaseModel):
    """运行时声明（代码 Manifest 为唯一事实源）

    预算字段是**运行时默认值**：Agent 的 `chat_modes[runtime_key]` 可逐项覆盖,
    解析优先级 = Agent 覆盖 > 运行时默认（三级回退的最后一级由本文件承担）。
    """

    key: RuntimeKey = Field(description="运行时键: fast / thinking / expert")
    name: str = Field(description="展示名")
    description: str = Field(description="一句话说明（前端选择器直接展示）")
    kernel: RuntimeKernel = Field(description="执行内核")
    legacy_exec_mode: str = Field(
        description="旧执行模式投影(fast/thinking/deep), 供存量接口与用量口径兼容"
    )
    evidence_loop: bool = Field(
        description="是否进入有界取证/工具循环(False=固定检索或单轮直答)"
    )
    verify_rounds: int = Field(default=0, description="取证后的自检补证轮次(专家内核>0)")
    search_rounds: int = Field(default=1, description="检索轮次")
    prefer_rerank: bool = Field(default=False, description="检索后是否单独精排")
    think_level: ThinkLevel = Field(default="off", description="默认思考档位")
    max_loops: int = Field(default=2, description="ReAct 轮次上限")
    max_model_calls: int = Field(default=3, description="模型调用上限")
    max_tool_calls: int = Field(default=4, description="工具调用上限")
    wall_clock_s: int = Field(default=30, description="墙钟预算(秒)")

    @property
    def is_dynamic(self) -> bool:
        """是否面向动态 Agent（三个内置运行时均如此; 保留扩展位）"""
        return True

    def budget(self) -> dict:
        """预算字段快照（Agent 覆盖项的合并基线）"""
        return {
            "think_level": self.think_level,
            "search_rounds": self.search_rounds,
            "max_loops": self.max_loops,
            "max_model_calls": self.max_model_calls,
            "max_tool_calls": self.max_tool_calls,
            "wall_clock_s": self.wall_clock_s,
            "verify_rounds": self.verify_rounds,
        }

    def to_mode_config(self):
        """运行时默认预算 → 通用执行器 ModeConfig（延迟导入避免循环依赖）"""
        from module_agent.service.agent_runner import ModeConfig

        return ModeConfig(
            max_loops=self.max_loops,
            max_model_calls=self.max_model_calls,
            max_tool_calls=self.max_tool_calls,
            wall_clock_s=self.wall_clock_s,
            think_level_plan=self.think_level,
            think_level_answer="off",
            verify_rounds=self.verify_rounds,
            runtime_key=self.key.value,
        )


class RuntimeDecision(BaseModel):
    """运行时解析结果（纯数据, 可下发前端）"""

    runtime: RuntimeSpec = Field(description="命中的运行时")
    requested: str = Field(description="归一化后的请求运行时(auto/fast/thinking/expert)")
    reason: str = Field(description="决策理由(前端展示'为什么用这个运行时')")
    config: object = Field(description="合并 Agent 覆盖后的运行参数(ChatModeConfig)")

    @property
    def key(self) -> str:
        return self.runtime.key.value

    @property
    def exec_mode(self) -> str:
        """旧执行模式投影（fast/thinking/deep），存量接口兼容"""
        return self.runtime.legacy_exec_mode
