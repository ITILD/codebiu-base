"""baby_name_sancai Skill(static): 候选名字的三才五格评分

按康熙笔画计算天/人/地/外/总五格数理吉凶与天人地三才配置,
给出 0-100 综合分并排序。起名流程最后一步: 对模型生成的候选名逐个复核。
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
from module_life.utils.baby_name.sancai import evaluate_name

if TYPE_CHECKING:  # 仅类型注解用, 运行期不导入(避免注册链循环)
    from module_agent.service.skill_runtime import (
        CapabilityResolution,
        ProgressFn,
        SkillContext,
    )

#: 单次最多评分的候选名数量(防模型一次塞入过长名单)
MAX_NAMES = 30

register_skill(
    SkillManifest(
        namespace="sys",
        key="baby_name_sancai",
        name="三才五格评分",
        description=(
            "对候选姓名逐个计算三才五格(天/人/地/外/总)数理吉凶与三才配置, "
            "返回 0-100 综合分并降序排列。"
            "当已生成候选名、需要挑出数理最吉的几个时调用; surname 为姓氏, "
            "names 为候选名列表(带姓或不带姓均可)。"
        ),
        category=SkillCategory.GENERATION.value,
        nature=SkillNature.STATIC.value,
        impl_ref="module_life.skills.baby_name.sancai:run",
        input_schema={
            "type": "object",
            "required": ["surname", "names"],
            "properties": {
                "surname": {"type": "string", "maxLength": 4, "description": "宝宝姓氏(支持复姓)"},
                "names": {
                    "type": "array",
                    "items": {"type": "string", "maxLength": 20},
                    "minItems": 1,
                    "maxItems": MAX_NAMES,
                    "description": f"候选名列表(1-{MAX_NAMES} 个; 可含姓也可只写名)",
                },
            },
        },
        output_schema={
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Markdown 评分表(按综合分降序)"},
                "results": {"type": "array", "description": "逐名结构化评分结果"},
            },
        },
        execution=ExecutionSpec(modes=["inline"], inline_timeout_s=20, resource_domain="none"),
        idempotency=IdempotencySpec(keys=[]),
        retry=RetrySpec(max=1),
        side_effects="read",
        agent_callable=True,
    )
)


def _split_given(surname: str, raw: object) -> tuple[str, str]:
    """候选名归一化: 去空白; 若已带姓则剥离出名字部分"""
    name = str(raw or "").strip().replace(" ", "")
    if not name:
        raise ValueError("names 中存在空字符串")
    if surname and name.startswith(surname) and len(name) > len(surname):
        return name, name[len(surname):]
    return surname + name, name


def _score_one(surname: str, raw: object) -> dict:
    """单个姓名评分(结构对齐 SancaiResult)"""
    full_name, given = _split_given(surname, raw)
    if not given:
        raise ValueError(f"候选名不能只有姓氏: {raw!r}")
    r = evaluate_name(surname, given)
    return {
        "name": full_name,
        "given": given,
        "score": r.score,
        "sancai": r.sancai,
        "grid_lucks": r.grid_lucks,
        "tian_ge": r.tian_ge,
        "ren_ge": r.ren_ge,
        "di_ge": r.di_ge,
        "wai_ge": r.wai_ge,
        "zong_ge": r.zong_ge,
        "estimated_chars": r.estimated_chars,
        "summary": r.summary(),
    }


def _render_markdown(results: list[dict]) -> str:
    """评分表(Markdown 表格, 模型可直接转述给用户)"""
    lines = [
        "## 三才五格评分(按综合分降序)",
        "",
        "| 排名 | 姓名 | 综合分 | 三才 | 天格 | 人格 | 地格 | 外格 | 总格 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for idx, item in enumerate(results, start=1):
        luck = item["grid_lucks"]
        lines.append(
            f"| {idx} | {item['name']} | {item['score']} | {item['sancai']} | "
            f"{item['tian_ge']}{luck.get('天格', '')} | {item['ren_ge']}{luck.get('人格', '')} | "
            f"{item['di_ge']}{luck.get('地格', '')} | {item['wai_ge']}{luck.get('外格', '')} | "
            f"{item['zong_ge']}{luck.get('总格', '')} |"
        )
    estimated = sorted({ch for item in results for ch in item["estimated_chars"]})
    if estimated:
        lines += ["", f"> 笔画为估算值的字: {'、'.join(estimated)}(未收录于康熙笔画表, 仅供参考)。"]
    lines += ["", "> 数理吉凶依 81 数理表, 三才依天/人/地格五行生克; 仅作起名参考。"]
    return "\n".join(lines)


async def run(
    skill_input: dict,
    ctx: SkillContext,
    caps: CapabilityResolution,
    progress: ProgressFn,
) -> dict:
    """候选名三才五格评分(按综合分降序返回)"""
    surname = str(skill_input.get("surname") or "").strip()
    if not surname or len(surname) > 4:
        raise ValueError("surname 必须为 1-4 个汉字的姓氏")
    raw_names = skill_input.get("names")
    if isinstance(raw_names, str):
        raw_names = [raw_names]
    if not isinstance(raw_names, (list, tuple)) or not raw_names:
        raise ValueError("names 必须为非空候选名数组")
    if len(raw_names) > MAX_NAMES:
        raise ValueError(f"单次最多评分 {MAX_NAMES} 个候选名, 收到 {len(raw_names)} 个")

    await progress(10, "整理候选名")
    # 去重(保持输入顺序), 逐个评分
    unique: list[object] = []
    seen: set[str] = set()
    for raw in raw_names:
        key = str(raw or "").strip().replace(" ", "")
        if key and key not in seen:
            seen.add(key)
            unique.append(raw)

    results = []
    total = len(unique)
    for idx, raw in enumerate(unique, start=1):
        results.append(_score_one(surname, raw))
        await progress(10 + 80 * idx / total, f"评分 {idx}/{total}")
    results.sort(key=lambda item: item["score"], reverse=True)

    await progress(100, "评分完成")
    return {"text": _render_markdown(results), "results": results}
