"""宝宝起名基础推算的纯规则实现(供 Skill 与控制器共用)

严格程序计算, 零模型依赖:
- 四柱干支: 儒略日 + 天文节气时刻(精度优于 1 分钟)
- 五行: 天干 + 地支主气计数, 附地支藏干明细与扶抑法喜用参考
- 星座: 公历日期区间
- 生肖: 以立春为界
- 三才五格: 姓氏天格基准
- 塔罗/佛道基督民俗: 固定规则映射

凡涉及数字与干支, 一律由本模块给出, 禁止交由大模型推测。
"""

from __future__ import annotations

import datetime as dt

from module_life.utils.baby_name.almanac import (
    GAN,
    GAN_WUXING_MAP,
    ZHI,
    ZHI_WUXING_MAP,
    ZODIAC_HINTS,
    get_zodiac,
    year_pillar,
)
from module_life.utils.baby_name.constellation import get_constellation
from module_life.utils.baby_name.folklore import FOLK_REFERENCES, ReferenceEnum
from module_life.utils.baby_name.religion import (
    get_benming_buddha,
    get_christian_theme,
    get_taishi,
)
from module_life.utils.baby_name.strokes import stroke_of
from module_life.utils.baby_name.tarot import get_tarot
from module_life.utils.baby_name.wuxing import analyze_wuxing

#: 参考体系合法键(与前端多选卡片同源)
REFERENCE_KEYS = [ref.key for ref in FOLK_REFERENCES.values()]


def normalize_references(raw: object) -> list[str]:
    """参考体系归一化: 接受键(wuxing)或中文标签(五行八字), 去重保序"""
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, (list, tuple)):
        raise ValueError("references 必须为数组")
    alias = {ref.key: ref.key for ref in FOLK_REFERENCES.values()}
    alias.update({ref.label: ref.key for ref in FOLK_REFERENCES.values()})
    refs: list[str] = []
    for item in raw:
        key = alias.get(str(item).strip())
        if key and key not in refs:
            refs.append(key)
    if not refs:
        raise ValueError(f"references 至少选择一项(可选: {', '.join(REFERENCE_KEYS)})")
    return refs


def normalize_birth(birth_date: object, birth_time: object) -> tuple[str, str, bool]:
    """出生信息校验与归一化

    :return: (YYYY-MM-DD, HH:MM, 时间是否为估算值)
    """
    date_text = str(birth_date or "").strip()
    try:
        dt.date.fromisoformat(date_text)
    except ValueError as e:
        raise ValueError(f"birth_date 必须是公历 YYYY-MM-DD, 收到: {date_text!r}") from e
    time_text = str(birth_time or "").strip()
    if not time_text:
        return date_text, "12:00", True
    try:
        hour, minute = time_text.split(":")
        hour_i, minute_i = int(hour), int(minute)
        if not (0 <= hour_i <= 23 and 0 <= minute_i <= 59):
            raise ValueError
    except ValueError as e:
        raise ValueError(f"birth_time 必须是 HH:MM(24小时制), 收到: {time_text!r}") from e
    return date_text, f"{hour_i:02d}:{minute_i:02d}", False


def surname_stroke_base(surname: str) -> dict:
    """姓氏五格基准(天格由姓氏决定; 完整五格待名字生成后评定)"""
    strokes: dict[str, int] = {}
    estimated: list[str] = []
    for ch in surname:
        n, exact = stroke_of(ch)
        strokes[ch] = n
        if not exact:
            estimated.append(ch)
    tian = sum(strokes.values()) + (1 if len(surname) == 1 else 0)
    return {"surname_strokes": strokes, "estimated_chars": estimated, "tian_ge": tian}


def calculate(
    surname: str, gender: str, birth_date: str, birth_time: str, refs: list[str]
) -> dict:
    """按勾选的体系逐个严格推算(未勾选不计算)"""
    data: dict = {}
    if ReferenceEnum.WUXING in refs:
        w = analyze_wuxing(birth_date, birth_time)
        data["wuxing"] = {
            "pillars": [
                {
                    "label": label,
                    "ganzhi": name,
                    "wuxing": GAN_WUXING_MAP[name[0]] + ZHI_WUXING_MAP[name[1]],
                }
                for label, name in zip(w["pillar_labels"], w["pillar_names"])
            ],
            "counts": w["counts"],
            "canggan": w["canggan"],
            "day_master": w["day_master"],
            "strength": w["strength"],
            "favorable": w["favorable"],
            "summary": w["summary"],
        }
    if ReferenceEnum.CONSTELLATION in refs:
        c = get_constellation(birth_date)
        data["constellation"] = {
            "name": c.name,
            "date_range": c.date_range,
            "element": c.element,
            "traits": c.traits,
            "summary": c.summary(),
        }
    if ReferenceEnum.ZODIAC in refs:
        zodiac = get_zodiac(birth_date)
        y_gan, y_zhi = year_pillar(dt.date.fromisoformat(birth_date))
        data["zodiac"] = {
            "name": zodiac,
            "year_ganzhi": GAN[y_gan] + ZHI[y_zhi],
            "favorable_chars": ZODIAC_HINTS.get(zodiac, ""),
            "summary": f"生肖{zodiac}。{ZODIAC_HINTS.get(zodiac, '')}",
        }
    if ReferenceEnum.TAROT in refs:
        data["tarot"] = get_tarot(birth_date)
    if ReferenceEnum.SANCAI in refs:
        data["sancai"] = surname_stroke_base(surname)
        data["sancai"]["note"] = "完整五格需待名字生成后逐个评定"
    if ReferenceEnum.BUDDHISM in refs:
        data["buddhism"] = get_benming_buddha(birth_date)
    if ReferenceEnum.TAOISM in refs:
        data["taoism"] = get_taishi(birth_date)
    if ReferenceEnum.CHRISTIAN in refs:
        data["christian"] = get_christian_theme(birth_date)
    return data


def render_markdown(
    surname: str,
    gender: str,
    birth_date: str,
    birth_time: str,
    time_estimated: bool,
    refs: list[str],
    data: dict,
) -> str:
    """把推算结果渲染为对模型友好的 Markdown(模型据此起名, 也可直接展示用户)"""
    lines: list[str] = [
        "## 起名基础推算",
        f"- 姓氏: {surname}",
        f"- 性别: {gender or '未知'}",
        f"- 公历生日: {birth_date} {birth_time}" + ("(时间未提供, 时柱按午时估算)" if time_estimated else ""),
        f"- 参考体系: {'、'.join(FOLK_REFERENCES[k].label for k in refs)}",
        "",
    ]
    w = data.get("wuxing")
    if w:
        lines.append("### 五行八字")
        lines.append(
            "- 四柱: "
            + " ".join(f"{p['label']}{p['ganzhi']}({p['wuxing']})" for p in w["pillars"])
        )
        lines.append(
            "- 五行个数: " + "、".join(f"{k}{v}" for k, v in w["counts"].items())
        )
        lines.append(f"- 日主: {w['day_master']}({w['strength']})")
        lines.append(f"- 喜用神: {'、'.join(w['favorable']) or '无明显偏枯'}")
        lines.append(f"- 结论: {w['summary']}")
        lines.append("")
    c = data.get("constellation")
    if c:
        lines.append("### 星座")
        lines.append(f"- {c['name']}({c['date_range']}), 属{c['element']}象; 特质: {c['traits']}")
        lines.append("")
    z = data.get("zodiac")
    if z:
        lines.append("### 生肖")
        lines.append(f"- 生肖{z['name']}, 年柱{z['year_ganzhi']}; {z['favorable_chars']}")
        lines.append("")
    s = data.get("sancai")
    if s:
        strokes = "、".join(f"{ch}{n}画" for ch, n in s["surname_strokes"].items())
        est = f"(其中 {'、'.join(s['estimated_chars'])} 为估算笔画)" if s["estimated_chars"] else ""
        lines.append("### 三才五格(姓氏基准)")
        lines.append(f"- 姓氏笔画: {strokes}{est}")
        lines.append(f"- 天格: {s['tian_ge']}(由姓氏决定); {s['note']}")
        lines.append("")
    t = data.get("tarot")
    if t:
        lines.append("### 生命塔罗牌")
        lines.append(f"- {t['summary']}")
        lines.append("")
    b = data.get("buddhism")
    if b:
        lines.append("### 佛教民俗")
        lines.append(f"- {b['summary']}")
        lines.append("")
    d = data.get("taoism")
    if d:
        lines.append("### 道教民俗")
        lines.append(f"- {d['summary']}")
        lines.append("")
    ch = data.get("christian")
    if ch:
        lines.append("### 基督民俗")
        lines.append(f"- {ch['summary']}")
        lines.append("")
    lines.append(
        "> 以上为经典规则的通用近似推算, 仅供起名参考; "
        "候选名请结合喜用五行与生肖宜用字根择字, 再用三才五格技能复核评分。"
    )
    return "\n".join(lines)


def build_report(
    surname: object,
    gender: object,
    birth_date: object,
    birth_time: object,
    references: object,
) -> dict:
    """校验 → 严格推算 → 生成报告(text + 结构化 data)

    :raises ValueError: 入参不合法(控制器转 400 / Skill 转 invalid_input)
    """
    surname_text = str(surname or "").strip()
    if not surname_text or len(surname_text) > 4:
        raise ValueError("surname 必须为 1-4 个汉字的姓氏")
    gender_text = str(gender or "未知").strip() or "未知"
    date_text, time_text, time_estimated = normalize_birth(birth_date, birth_time)
    refs = normalize_references(references)
    data = calculate(surname_text, gender_text, date_text, time_text, refs)
    text = render_markdown(
        surname_text, gender_text, date_text, time_text, time_estimated, refs, data
    )
    return {"text": text, "data": data}
