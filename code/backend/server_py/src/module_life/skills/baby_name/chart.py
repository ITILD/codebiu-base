"""baby_name_chart Skill(static): 宝宝起名基础推算

按姓氏 + 公历出生日期/时间, 对用户勾选的民俗体系做**严格程序计算**:
五行八字(喜用神) / 生肖 / 星座 / 三才五格(姓氏基准) / 塔罗 / 佛道基督民俗。
纯规则算法, 零模型依赖(CA-06), 是起名智能体的第一步取证工具。

计算实现位于 utils/baby_name/report.py, 与 /life/baby-name/chart 控制器共用,
保证"页面直算"与"Agent 工具调用"结果完全一致。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from module_agent.skills.manifest import (
    ExecutionSpec,
    IdempotencySpec,
    RetrySpec,
    SkillCategory,
    SkillManifest,
    SkillNature,
)
from module_agent.skills.registry import register_skill
from module_life.utils.baby_name.report import REFERENCE_KEYS, build_report

if TYPE_CHECKING:  # 仅类型注解用, 运行期不导入(避免注册链循环)
    from module_agent.service.skill_runtime import (
        CapabilityResolution,
        ProgressFn,
        SkillContext,
    )

register_skill(
    SkillManifest(
        namespace="sys",
        key="baby_name_chart",
        name="起名基础推算",
        description=(
            "宝宝起名第一步: 按姓氏与公历出生日期/时间, 严格推算五行八字喜用神、生肖、"
            "星座、三才五格(姓氏基准)、塔罗与佛道基督民俗参考。"
            "禁止由模型自行推算干支/五行/星座/笔画, 必须调用本技能取数; "
            "拿到结果后再据此生成候选名。"
        ),
        category=SkillCategory.GENERATION.value,
        nature=SkillNature.STATIC.value,
        impl_ref="module_life.skills.baby_name.chart:run",
        input_schema={
            "type": "object",
            "required": ["surname", "birth_date", "references"],
            "properties": {
                "surname": {"type": "string", "maxLength": 4, "description": "宝宝姓氏(支持复姓)"},
                "gender": {
                    "type": "string",
                    "enum": ["男", "女", "未知"],
                    "default": "未知",
                    "description": "性别(影响名字风格, 不参与命理计算)",
                },
                "birth_date": {
                    "type": "string",
                    "description": "公历出生日期 YYYY-MM-DD(必须为公历, 非农历)",
                },
                "birth_time": {
                    "type": "string",
                    "default": "12:00",
                    "description": "出生时间 HH:MM(24小时制); 不确定时可省略, 时柱按午时估算",
                },
                "references": {
                    "type": "array",
                    "items": {"type": "string", "enum": REFERENCE_KEYS},
                    "minItems": 1,
                    "description": (
                        "勾选的民俗参考体系(可多选): wuxing 五行八字 / sancai 三才五格 / "
                        "constellation 星座 / zodiac 生肖 / tarot 塔罗 / buddhism 佛教 / "
                        "taoism 道教 / christian 基督"
                    ),
                },
            },
        },
        output_schema={
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Markdown 形式的推算式报告(可直接展示给用户)"},
                "data": {"type": "object", "description": "各体系结构化推算结果"},
            },
        },
        execution=ExecutionSpec(modes=["inline"], inline_timeout_s=20, resource_domain="none"),
        idempotency=IdempotencySpec(keys=[]),
        retry=RetrySpec(max=1),
        side_effects="read",
        agent_callable=True,
    )
)


async def run(
    skill_input: dict,
    ctx: SkillContext,
    caps: CapabilityResolution,
    progress: ProgressFn,
) -> dict:
    """起名基础推算(严格程序计算, 各体系按勾选独立执行)"""
    await progress(15, "校验出生信息")
    report = build_report(
        skill_input.get("surname"),
        skill_input.get("gender"),
        skill_input.get("birth_date"),
        skill_input.get("birth_time"),
        skill_input.get("references"),
    )
    await progress(100, "推算完成")
    return report
