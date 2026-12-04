"""宝宝起名内置 Skill(static): 基础推算 + 三才五格评分

- baby_name_chart : 五行八字/生肖/星座/姓氏五格基准等严格程序推算(起名第一步)
- baby_name_sancai: 候选名字的三才五格数理评分(起名最后一步)
"""

from module_life.skills.baby_name import chart, sancai  # noqa: F401 (导入即注册)
