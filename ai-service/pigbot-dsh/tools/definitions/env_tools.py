# -*- coding: utf-8 -*-
"""
PigBot DSH - Environment Monitoring Atomic Tool
==============================================
Tool: query_today_environment (L0 Read-Only)
Queries real-time micro-climate IoT sensor metrics (temperature, humidity,
ammonia NH3, CO2, H2S) for a specific pen or farm sector with comfort evaluation.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field

from ..contracts import RiskLevel, SecurityContext, ToolContract
from ..data_source import (
    SOURCE_DEMO,
    SOURCE_LIVE,
    DataUnavailableError,
    demo_data_allowed,
)

logger = logging.getLogger("pigbot_dsh.env_tools")


class SensorMetrics(BaseModel):
    """IoT Environmental Sensor Metrics"""
    temperature: float = Field(..., description="猪舍温度 (℃)")
    humidity: float = Field(..., description="相对湿度 (%)")
    ammonia: float = Field(..., description="氨气浓度 (ppm)")
    co2: float = Field(default=600.0, description="二氧化碳浓度 (ppm)")
    h2s: float = Field(default=1.5, description="硫化氢浓度 (ppm)")

    model_config = ConfigDict(extra="ignore")


class QueryTodayEnvironmentInput(BaseModel):
    """Input schema for query_today_environment"""
    area: str = Field(
        default="全场",
        description="目标栏舍或区域，如 '01 扇区核心保育舍'、'02 扇区育肥区'、'全场'。默认为 '全场'",
    )

    model_config = ConfigDict(extra="forbid")


class QueryTodayEnvironmentOutput(BaseModel):
    """Output schema for query_today_environment"""
    area: str = Field(..., description="查询区域")
    timestamp: str = Field(..., description="传感器采样时间戳 (ISO 8601)")
    sensors: SensorMetrics = Field(..., description="传感器数据指标")
    comfort_status: str = Field(
        ...,
        description="舒适度状态评估: optimal (优良), acceptable (尚可), warning (警戒), critical (严重超标)",
    )
    warnings: List[str] = Field(default_factory=list, description="环境告警提示列表")
    data_source: str = Field(
        default=SOURCE_LIVE,
        description=(
            "数据来源标识：'live_backend' 表示真实传感器读数，"
            "'demo_fixture' 表示演示用预设值（不代表任何真实猪舍环境）。"
        ),
    )

    model_config = ConfigDict(extra="ignore")


# Sector preset mock data
_SECTOR_ENVIRONMENT_PRESETS: Dict[str, Dict[str, Any]] = {
    "01 扇区核心保育舍": {
        "temperature": 24.5,
        "humidity": 60.0,
        "ammonia": 12.0,
        "co2": 650.0,
        "h2s": 1.2,
    },
    "01栋保育舍": {
        "temperature": 24.5,
        "humidity": 60.0,
        "ammonia": 12.0,
        "co2": 650.0,
        "h2s": 1.2,
    },
    "02 扇区育肥区": {
        "temperature": 26.0,
        "humidity": 68.0,
        "ammonia": 25.0,  # Warning level > 20ppm
        "co2": 950.0,
        "h2s": 2.8,
    },
    "02栋育肥舍": {
        "temperature": 26.0,
        "humidity": 68.0,
        "ammonia": 25.0,
        "co2": 950.0,
        "h2s": 2.8,
    },
    "办公区": {
        "temperature": 22.0,
        "humidity": 55.0,
        "ammonia": 2.0,
        "co2": 450.0,
        "h2s": 0.2,
    },
    "全场": {
        "temperature": 23.5,
        "humidity": 62.0,
        "ammonia": 14.5,
        "co2": 720.0,
        "h2s": 1.5,
    },
}


def _evaluate_comfort_status(sensors: SensorMetrics) -> tuple[str, List[str]]:
    """Determine comfort status and generate warning text"""
    warnings: List[str] = []
    
    # Check Ammonia NH3 (Threshold: 20 ppm warning, 30 ppm critical)
    if sensors.ammonia >= 30.0:
        warnings.append(f"氨气浓度严重超标 (当前: {sensors.ammonia} ppm ≥ 30 ppm)，易引发急性呼吸道损伤")
        return "critical", warnings
    elif sensors.ammonia > 20.0:
        warnings.append(f"氨气浓度超标 (当前: {sensors.ammonia} ppm > 20 ppm 警戒线)，易诱发两头乌气喘病")

    # Check Temperature (Liangtouwu optimal: 18-28 ℃)
    if sensors.temperature > 32.0 or sensors.temperature < 10.0:
        warnings.append(f"环境温度严重偏离舒适区 (当前: {sensors.temperature} ℃)")
        return "critical", warnings
    elif sensors.temperature > 28.0:
        warnings.append(f"环境温度偏高 (当前: {sensors.temperature} ℃)，需注意防暑降温")
    elif sensors.temperature < 16.0:
        warnings.append(f"环境温度偏低 (当前: {sensors.temperature} ℃)，需注意保暖防贼风")

    # Check Humidity (Optimal: 50% - 75%)
    if sensors.humidity > 85.0:
        warnings.append(f"舍内湿度过高 (当前: {sensors.humidity} %)，垫料易滋生病菌")
    elif sensors.humidity < 40.0:
        warnings.append(f"舍内空气干燥 (当前: {sensors.humidity} %)，易导致粉尘悬浮")

    if warnings:
        return "warning", warnings
    
    # Check optimal vs acceptable
    if 20.0 <= sensors.temperature <= 26.0 and 55.0 <= sensors.humidity <= 70.0 and sensors.ammonia <= 15.0:
        return "optimal", []
    
    return "acceptable", []


async def handle_query_today_environment(
    args: Dict[str, Any],
    context: Optional[SecurityContext] = None,
) -> Dict[str, Any]:
    """
    Handler implementation for query_today_environment.
    """
    area = args.get("area", "全场").strip() if args else "全场"
    if not area:
        area = "全场"

    # There is no sensor integration behind this tool yet.
    #
    # It advertises "real-time micro-climate IoT sensor metrics" but every value
    # below is a hand-written constant, so the comfort assessment and any
    # ventilation advice derived from it describe a shed that does not exist. In
    # live mode that must surface as a gap rather than as a confident reading.
    if not demo_data_allowed():
        raise DataUnavailableError(
            resource=f"environment sensors for '{area}'",
            reason="no environmental sensor source is wired to this tool",
            hint=(
                "Readings would be hard-coded presets, not measurements. Connect the "
                "shed sensor feed, or set PIGBOT_DATA_MODE=demo for presentations."
            ),
        )

    matched_preset = None
    for key, val in _SECTOR_ENVIRONMENT_PRESETS.items():
        if key in area or area in key:
            matched_preset = val
            break

    if not matched_preset:
        matched_preset = _SECTOR_ENVIRONMENT_PRESETS["全场"]

    logger.warning("[ENV][DEMO-FIXTURE] Serving preset climate values for '%s'", area)

    sensors = SensorMetrics(
        temperature=float(matched_preset["temperature"]),
        humidity=float(matched_preset["humidity"]),
        ammonia=float(matched_preset["ammonia"]),
        co2=float(matched_preset.get("co2", 600.0)),
        h2s=float(matched_preset.get("h2s", 1.5)),
    )

    comfort_status, warnings = _evaluate_comfort_status(sensors)

    return QueryTodayEnvironmentOutput(
        area=area,
        timestamp=datetime.now(timezone.utc).isoformat(),
        sensors=sensors,
        comfort_status=comfort_status,
        warnings=warnings,
        data_source=SOURCE_DEMO,
    ).model_dump()


query_today_environment_contract = ToolContract(
    name="query_today_environment",
    description="查询猪场特定分区或全场当前 IoT 传感器环境数据（温湿度、氨气、CO2、硫化氢等）。",
    risk_level=RiskLevel.L0,
    input_model=QueryTodayEnvironmentInput,
    output_model=QueryTodayEnvironmentOutput,
    timeout_seconds=3.0,
    max_retries=2,
    retry_backoff_base=0.5,
    side_effects=False,
    is_deterministic=True,
    requires_approval=False,
)
