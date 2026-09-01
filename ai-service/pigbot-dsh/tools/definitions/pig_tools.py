# -*- coding: utf-8 -*-
"""
PigBot DSH - Single Pig Snapshot Atomic Tool
===========================================
Tool: get_single_pig_snapshot (L0 Read-Only)
Retrieves the comprehensive digital profile of a specific Jinhua Liangtouwu pig,
including real-time physiological signs, health score, and lifecycle time-series.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field

from ..contracts import RiskLevel, SecurityContext, ToolContract
from ..data_source import (
    SOURCE_DEMO,
    SOURCE_LIVE,
    DataUnavailableError,
    demo_data_allowed,
)

logger = logging.getLogger("pigbot_dsh.pig_tools")


class LifecycleMonth(BaseModel):
    """Monthly feeding and weight growth profile"""
    month: int = Field(..., ge=1, description="月龄")
    feed_count: int = Field(default=0, ge=0, description="月度累计采食次数")
    feed_duration_mins: int = Field(default=0, ge=0, description="月度采食总时长(分钟)")
    water_count: int = Field(default=0, ge=0, description="月度饮水次数")
    water_duration_mins: int = Field(default=0, ge=0, description="月度饮水总时长(分钟)")
    weight_kg: float = Field(..., ge=0.0, description="月末实测体重(kg)")

    model_config = ConfigDict(extra="ignore")


class GetSinglePigSnapshotInput(BaseModel):
    """Input parameters for get_single_pig_snapshot"""
    pig_id: str = Field(
        ...,
        pattern=r"^[A-Za-z0-9_-]+$",
        description="生猪唯一标识耳标号，例如 'PIG001', 'LTW-002'",
    )

    model_config = ConfigDict(extra="forbid")


class GetSinglePigSnapshotOutput(BaseModel):
    """Output schema for get_single_pig_snapshot"""
    pig_id: str = Field(..., description="生猪耳标号")
    breed: str = Field(default="两头乌", description="品种名称")
    score: int = Field(..., ge=0, le=100, description="综合健康评分 (0-100)")
    body_temp: float = Field(..., description="实时体温 (℃)")
    activity_level: int = Field(..., ge=0, le=100, description="活跃度评分 (0-100)")
    issue: Optional[str] = Field(default=None, description="当前体况或健康异常描述")
    current_month: int = Field(default=3, ge=1, description="当前月龄")
    current_weight_kg: float = Field(default=38.2, ge=0.0, description="当前体重 (kg)")
    lifecycle: List[LifecycleMonth] = Field(default_factory=list, description="生命周期历史时序数组")
    data_source: str = Field(
        default=SOURCE_LIVE,
        description=(
            "数据来源标识：'live_backend' 表示真实后端记录，"
            "'demo_fixture' 表示演示用示例数据（不得用于生产决策）。"
        ),
    )

    model_config = ConfigDict(extra="ignore")


# Canned profiles served ONLY when PIGBOT_DATA_MODE=demo. These are presentation
# fixtures, not livestock records; see tools/data_source.py.
_KNOWN_PIG_PROFILES: Dict[str, Dict[str, Any]] = {
    "PIG001": {
        "pig_id": "PIG001",
        "breed": "两头乌",
        "score": 95,
        "body_temp": 38.5,
        "activity_level": 80,
        "issue": "健康状况优良，体况饱满",
        "current_month": 3,
        "current_weight_kg": 38.2,
        "lifecycle": [
            {"month": 1, "feed_count": 88, "feed_duration_mins": 420, "water_count": 120, "water_duration_mins": 90, "weight_kg": 12.5},
            {"month": 2, "feed_count": 92, "feed_duration_mins": 450, "water_count": 130, "water_duration_mins": 95, "weight_kg": 24.8},
            {"month": 3, "feed_count": 95, "feed_duration_mins": 480, "water_count": 140, "water_duration_mins": 100, "weight_kg": 38.2},
        ],
    },
    "PIG002": {
        "pig_id": "PIG002",
        "breed": "两头乌",
        "score": 65,
        "body_temp": 39.8,
        "activity_level": 55,
        "issue": "疑似温热与轻度干咳，需关注呼吸道健康",
        "current_month": 3,
        "current_weight_kg": 25.5,
        "lifecycle": [
            {"month": 1, "feed_count": 75, "feed_duration_mins": 380, "water_count": 100, "water_duration_mins": 80, "weight_kg": 11.0},
            {"month": 2, "feed_count": 78, "feed_duration_mins": 390, "water_count": 110, "water_duration_mins": 85, "weight_kg": 19.2},
            {"month": 3, "feed_count": 70, "feed_duration_mins": 340, "water_count": 105, "water_duration_mins": 80, "weight_kg": 25.5},
        ],
    },
    "PIG007": {
        "pig_id": "PIG007",
        "breed": "两头乌",
        "score": 58,
        "body_temp": 39.5,
        "activity_level": 45,
        "issue": "食欲下降且活动减弱，建议现场兽医巡检",
        "current_month": 4,
        "current_weight_kg": 42.0,
        "lifecycle": [
            {"month": 1, "feed_count": 80, "feed_duration_mins": 400, "water_count": 110, "water_duration_mins": 85, "weight_kg": 12.0},
            {"month": 2, "feed_count": 85, "feed_duration_mins": 420, "water_count": 120, "water_duration_mins": 90, "weight_kg": 23.5},
            {"month": 3, "feed_count": 82, "feed_duration_mins": 410, "water_count": 115, "water_duration_mins": 88, "weight_kg": 34.0},
            {"month": 4, "feed_count": 60, "feed_duration_mins": 300, "water_count": 95, "water_duration_mins": 70, "weight_kg": 42.0},
        ],
    },
}


async def handle_get_single_pig_snapshot(
    args: Dict[str, Any],
    context: Optional[SecurityContext] = None,
) -> Dict[str, Any]:
    """
    Handler implementation for get_single_pig_snapshot.
    First attempts to query backend API / bot_tools, with deterministic fallback.
    """
    pig_id = args.get("pig_id", "").strip().upper()
    if not pig_id:
        raise ValueError("Parameter 'pig_id' is required")

    backend_error: Optional[Exception] = None

    # The livestock backend is the source of truth.
    try:
        from v1.logic.bot_tools import tool_get_pig_info_by_id
        raw_res = await tool_get_pig_info_by_id(json.dumps({"pig_id": pig_id}))
        if raw_res and raw_res.startswith("{"):
            parsed = json.loads(raw_res)
            if isinstance(parsed, dict) and "score" in parsed and "body_temp" in parsed:
                # Format to schema
                lifecycle_raw = parsed.get("lifecycle", [])
                lifecycle = [
                    LifecycleMonth(
                        month=item.get("month", idx + 1),
                        feed_count=item.get("feed_count", 80),
                        feed_duration_mins=item.get("feed_duration_mins", 400),
                        water_count=item.get("water_count", 110),
                        water_duration_mins=item.get("water_duration_mins", 85),
                        weight_kg=float(item.get("weight_kg", 20.0)),
                    ).model_dump()
                    for idx, item in enumerate(lifecycle_raw)
                ]
                return GetSinglePigSnapshotOutput(
                    pig_id=pig_id,
                    breed=parsed.get("breed", "两头乌"),
                    score=int(parsed.get("score", 90)),
                    body_temp=float(parsed.get("body_temp", 38.5)),
                    activity_level=int(parsed.get("activity_level", 80)),
                    issue=parsed.get("issue"),
                    current_month=int(parsed.get("current_month", len(lifecycle) or 3)),
                    current_weight_kg=float(parsed.get("current_weight_kg", 38.0)),
                    lifecycle=lifecycle,
                    data_source=SOURCE_LIVE,
                ).model_dump()
    except Exception as e:
        # Was `logger.debug` followed by a fabricated profile, so a backend outage
        # produced a confident health reading and left no visible trace.
        logger.warning(
            "[PIG][SOURCE-FAILED] pig_id=%s backend lookup failed: %s: %s",
            pig_id, type(e).__name__, e,
        )
        backend_error = e

    if not demo_data_allowed():
        raise DataUnavailableError(
            resource=f"pig '{pig_id}'",
            reason=(
                f"the livestock backend did not return a usable record"
                + (f" ({type(backend_error).__name__}: {backend_error})" if backend_error else "")
            ),
            hint=(
                "Refusing to substitute representative values for a real animal. "
                "Set PIGBOT_DATA_MODE=demo for presentations without a backend."
            ),
        )

    # Demo mode only, and clearly labelled as such.
    if pig_id in _KNOWN_PIG_PROFILES:
        profile = dict(_KNOWN_PIG_PROFILES[pig_id])
        logger.warning("[PIG][DEMO-FIXTURE] Serving canned profile for %s", pig_id)
        return GetSinglePigSnapshotOutput(
            **profile, data_source=SOURCE_DEMO
        ).model_dump()

    # Demo mode with an ear tag that has no canned profile: a generic baseline
    # was previously invented for *any* id, which meant a typo'd ear tag returned
    # a healthy pig rather than "no such animal".
    default_profile = {
        "pig_id": pig_id,
        "breed": "两头乌",
        "score": 90,
        "body_temp": 38.6,
        "activity_level": 78,
        "issue": "示例数据（无真实记录）",
        "current_month": 3,
        "current_weight_kg": 35.0,
        "lifecycle": [
            {"month": 1, "feed_count": 80, "feed_duration_mins": 400, "water_count": 110, "water_duration_mins": 85, "weight_kg": 12.0},
            {"month": 2, "feed_count": 85, "feed_duration_mins": 420, "water_count": 120, "water_duration_mins": 90, "weight_kg": 23.0},
            {"month": 3, "feed_count": 90, "feed_duration_mins": 440, "water_count": 130, "water_duration_mins": 95, "weight_kg": 35.0},
        ],
    }
    logger.warning("[PIG][DEMO-FIXTURE] Serving generic baseline for unknown id %s", pig_id)
    return GetSinglePigSnapshotOutput(
        **default_profile, data_source=SOURCE_DEMO
    ).model_dump()


get_single_pig_snapshot_contract = ToolContract(
    name="get_single_pig_snapshot",
    description="查询单只金华两头乌生猪的全面数字档案，包含实时生理体征、健康评分、生命周期各月饲喂/体重时序。",
    risk_level=RiskLevel.L0,
    input_model=GetSinglePigSnapshotInput,
    output_model=GetSinglePigSnapshotOutput,
    timeout_seconds=5.0,
    max_retries=2,
    retry_backoff_base=0.5,
    side_effects=False,
    is_deterministic=True,
    requires_approval=False,
)
