"""宝宝起名控制器

- GET  /life/baby-name/reference-catalog : 民俗参考体系目录(前端多选卡片)
- POST /life/baby-name/chart             : 严格程序推算(与 Skill 共用同一实现)

推算与评分已收敛为内置 Skill(module_life/skills/baby_name);
这里的 chart 端点供前端在发送消息前直接取数, 确保五行/星座等结果绝不由大模型推测。
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from common.utils.fastapi_ex.exceptions import BusinessError
from module_authorization.dependencies.auth import get_current_user_id
from module_life.config.server import module_app
from module_life.utils.baby_name.folklore import get_reference_catalog
from module_life.utils.baby_name.report import build_report

router = APIRouter()


class BabyNameChartRequest(BaseModel):
    """起名基础推算请求(与 Skill input_schema 对齐)"""

    surname: str = Field(..., min_length=1, max_length=4, description="姓氏(支持复姓)")
    gender: str = Field(default="未知", description="性别: 男/女/未知")
    birth_date: str = Field(..., description="公历出生日期 YYYY-MM-DD")
    birth_time: str = Field(default="", description="出生时间 HH:MM; 空则按午时估算")
    references: list[str] = Field(default_factory=list, description="民俗参考体系键列表")


@router.get("/baby-name/reference-catalog", summary="起名参考体系目录")
async def reference_catalog(
    current_user_id: str = Depends(get_current_user_id),
) -> list[dict]:
    """八种民俗参考体系(五行/三才/星座/生肖/塔罗/佛/道/基督), 供前端多选"""
    return get_reference_catalog()


@router.post("/baby-name/chart", summary="起名基础推算(严格程序计算)")
async def baby_name_chart(
    payload: BabyNameChartRequest,
    current_user_id: str = Depends(get_current_user_id),
) -> dict:
    """按姓氏与出生信息严格推算五行/星座/生肖/三才基准等(不经过大模型)"""
    try:
        return build_report(
            payload.surname,
            payload.gender,
            payload.birth_date,
            payload.birth_time,
            payload.references,
        )
    except ValueError as e:
        raise BusinessError(str(e)) from e


module_app.include_router(router, tags=["生活-起名"])
