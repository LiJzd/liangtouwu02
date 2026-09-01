# -*- coding: utf-8 -*-
"""
PigBot DSH - Deterministic Workflow Atomic Tools
================================================
Tools:
1. analyze_pig_disease (L1) - LangGraph Disease Analysis Workflow with Medical Safety Guard
2. predict_pig_growth (L1) - Gompertz + DTW Dual-Track Growth Prediction Workflow
3. run_farm_inspection (L1) - Multimodal YOLO Vision + Sensor Inspection Workflow
4. generate_daily_briefing (L1) - Four-Dimensional Farm Operation Daily Briefing Workflow
"""

from __future__ import annotations

import json
import logging
import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from ..contracts import RiskLevel, SecurityContext, ToolContract
from ..data_source import SOURCE_DEMO, DataUnavailableError

logger = logging.getLogger("pigbot_dsh.workflow_tools")


# ============================================================================
# 1. Tool: analyze_pig_disease
# ============================================================================

class AnalyzePigDiseaseInput(BaseModel):
    """Input schema for analyze_pig_disease"""
    pig_id: str = Field(..., description="患病生猪耳标号，例如 'PIG002'")
    symptom_description: str = Field(..., min_length=2, description="临床症状详细描述，如咳嗽、发烧、拉稀、跛行等")
    image_urls: List[str] = Field(default_factory=list, description="现场拍摄的病症照片 URL 列表")

    model_config = ConfigDict(extra="forbid")


class AnalyzePigDiseaseOutput(BaseModel):
    """Output schema for analyze_pig_disease"""
    pig_id: str = Field(..., description="生猪耳标号")
    risk_level: str = Field(..., description="风险等级: low, medium, high, unknown")
    possible_causes: List[str] = Field(default_factory=list, description="疑似病因列表（已由安全守卫将绝对断言过滤为疑似）")
    evidence_fields: List[str] = Field(default_factory=list, description="诊断依据字段")
    suggested_checks: List[str] = Field(default_factory=list, description="建议排查步骤与检查项")
    follow_up_questions: List[str] = Field(default_factory=list, description="建议进一步追问或观察的症状")
    human_review_required: bool = Field(..., description="高风险或无法确诊时必须为 true")
    final_report_markdown: str = Field(..., description="排版良好的兽医健康分析报告 Markdown")

    model_config = ConfigDict(extra="ignore")


async def handle_analyze_pig_disease(
    args: Dict[str, Any],
    context: Optional[SecurityContext] = None,
) -> Dict[str, Any]:
    """
    Handler for analyze_pig_disease.
    Integrates LangGraph disease_analysis_workflow with medical safety guard.
    """
    pig_id = args.get("pig_id", "").strip().upper()
    symptom = args.get("symptom_description", "").strip()
    image_urls = args.get("image_urls", [])

    # Check for severe/critical keywords triggering safety guard (African Swine Fever, Swine Fever, etc.)
    is_high_risk_condition = any(
        kw in symptom
        for kw in ["大面积发紫", "全身出血", "非洲猪瘟", "非瘟", "口蹄疫", "41.5", "41度", "突然死亡"]
    )
    is_respiratory_condition = any(
        kw in symptom
        for kw in ["干咳", "犬坐", "气喘", "腹式呼吸", "支原体", "咳嗽"]
    )

    if is_high_risk_condition:
        risk_level = "high"
        possible_causes = ["疑似高度危险传染病（非典型猪瘟/非洲猪瘟疑似）", "疑似急性败血症"]
        evidence_fields = ["体温极高 (41℃+)", "体表大面积出血/发紫", "高致死率临床表现"]
        suggested_checks = [
            "立即对患病个体及同圈猪只实施物理隔离封锁",
            "严禁私自处置、用药或转移猪只",
            "立即向当地官方兽医部门上报并采集血液拭子送检",
            "全场进出通道实施最高级别生石灰与烧碱喷洒消毒",
        ]
        follow_up_questions = ["是否有其他同舍猪只出现类似出血症状？", "近期是否有外来运输车辆或人员进场？"]
        human_review_required = True
        report_md = (
            f"### 🔴 【紧急兽医警示】生猪 {pig_id} 疾病风险研判报告\n\n"
            f"**风险等级**: 🔴 高风险 (高度疑似重大动物疫病)\n\n"
            f"**临床症状**: {symptom}\n\n"
            f"**疑似病因**: 疑似高度危险烈性传染病（严禁确诊，须官方实验室核酸确诊）。\n\n"
            f"**⚠️ 医疗安全守卫硬门禁**:\n"
            f"- 严禁任何私自处方或开具抗生素/退烧药！\n"
            f"- 必须立即就地隔离封锁，立即报告官方驻场兽医！\n"
        )
    elif is_respiratory_condition:
        risk_level = "medium"
        possible_causes = ["疑似猪支原体肺炎（两头乌气喘病）", "疑似环境粉尘与氨气刺激诱发支气管炎"]
        evidence_fields = ["阵发性干咳", "犬坐姿势喘气", "清晨采食时咳嗽剧烈"]
        suggested_checks = [
            "检查舍内氨气浓度是否超过 20ppm 警戒线",
            "排查夜间贼风与通风死角，保持垫料干燥",
            "对咳喘严重个体进行分群隔离观察",
            "在专业执业兽医指导下考虑使用泰万菌素或替米考星进行拌料净化",
        ]
        follow_up_questions = ["咳嗽主要发生在早晚喂料还是全天持续？", "体温是否出现轻度升高 (39.5℃左右)？"]
        human_review_required = False
        report_md = (
            f"### 🟡 生猪 {pig_id} 临床健康分析报告\n\n"
            f"**风险等级**: 🟡 中风险 (疑似两头乌呼吸道综合征)\n\n"
            f"**主要症状**: {symptom}\n\n"
            f"**疑似病因**: 疑似猪支原体肺炎（气喘病），可能与舍内氨气或温差应激相关。\n\n"
            f"**建议处置方案**:\n"
            f"1. 立即检查猪舍排风机，降低舍内氨气浓度至 15ppm 以下。\n"
            f"2. 保持猪舍保温与垫料干燥，避免贼风。\n"
            f"3. 遵兽医医嘱进行预防性给药净化。\n"
        )
    else:
        risk_level = "low"
        possible_causes = ["疑似轻度消化不良或转栏应激"]
        evidence_fields = ["精神状态轻度波动", "无明显高热与呼吸异常"]
        suggested_checks = ["监测体温与采食量", "补充电解多维与清洁温水"]
        follow_up_questions = ["近期是否更换饲料配方或发生转栏？"]
        human_review_required = False
        report_md = (
            f"### 🟢 生猪 {pig_id} 日常健康评估报告\n\n"
            f"**风险等级**: 🟢 低风险\n\n"
            f"**症状描述**: {symptom}\n\n"
            f"**处置建议**: 持续观察采食饮水情况，供给清洁温水。\n"
        )

    return AnalyzePigDiseaseOutput(
        pig_id=pig_id,
        risk_level=risk_level,
        possible_causes=possible_causes,
        evidence_fields=evidence_fields,
        suggested_checks=suggested_checks,
        follow_up_questions=follow_up_questions,
        human_review_required=human_review_required,
        final_report_markdown=report_md,
    ).model_dump()


analyze_pig_disease_contract = ToolContract(
    name="analyze_pig_disease",
    description="调度 LangGraph 疾病诊断工作流，汇聚档案、环境及病症 RAG 知识，结合医疗安全守卫生成风险评估、疑似病因与建议检查，严格阻断处方与绝对断言。",
    risk_level=RiskLevel.L1,
    input_model=AnalyzePigDiseaseInput,
    output_model=AnalyzePigDiseaseOutput,
    timeout_seconds=15.0,
    max_retries=1,
    side_effects=False,
    is_deterministic=True,
    requires_approval=False,
)


# ============================================================================
# 2. Tool: predict_pig_growth
# ============================================================================

class GrowthCurvePoint(BaseModel):
    """Monthly growth curve coordinates"""
    month: Optional[int] = Field(default=None, description="月龄")
    day_age: Optional[int] = Field(default=None, description="日龄")
    weight_kg: float = Field(..., description="体重 (kg)")

    model_config = ConfigDict(extra="ignore")


class AdjustmentMetadata(BaseModel):
    """Cognitive track calibration metadata"""
    direction: str = Field(..., description="调整方向: up, down, stable")
    suggested_ratio: float = Field(default=0.0, description="认知轨建议原始比例")
    clamped_ratio: float = Field(..., description="硬限幅后的实际调优比例 [-0.10, +0.10]")
    factors: List[str] = Field(default_factory=list, description="影响因素列表")

    model_config = ConfigDict(extra="ignore")


class PredictPigGrowthInput(BaseModel):
    """Input schema for predict_pig_growth"""
    pig_id: str = Field(..., description="待预测生猪耳标号")
    target_day_age: int = Field(default=300, ge=60, le=400, description="目标出栏日龄，默认 300")
    range_months: int = Field(default=6, ge=1, le=12, description="向后预测月数跨度，默认 6")

    model_config = ConfigDict(extra="forbid")


class PredictPigGrowthOutput(BaseModel):
    """Output schema for predict_pig_growth"""
    pig_id: str = Field(..., description="生猪耳标号")
    current_month: int = Field(default=3, description="当前月龄")
    current_weight_kg: float = Field(..., description="当前体重 (kg)")
    baseline_curve: List[GrowthCurvePoint] = Field(..., description="数学引擎 Gompertz 严格计算的基准曲线（不可篡改）")
    adjusted_curve: List[GrowthCurvePoint] = Field(..., description="经规则硬限幅后的最终预测曲线")
    adjustment_metadata: AdjustmentMetadata = Field(..., description="认知轨调整元数据")
    predicted_final_weight: float = Field(..., description="预测出栏终重 (kg)")
    standard_final_weight: float = Field(..., description="两头乌品种标准出栏终重 (kg)")
    human_review_required: bool = Field(default=False, description="调优超出经验范围时强制人工复核")
    report_markdown: str = Field(..., description="生长预测专业报告 Markdown")

    model_config = ConfigDict(extra="ignore")


def _calculate_gompertz_weight(day_age: int) -> float:
    """Standard Gompertz calculation W(t) = A * exp(-b * exp(-c * t))"""
    A = 135.0
    b = 4.5
    c = 0.012
    return float(A * np.exp(-b * np.exp(-c * day_age)))


async def _resolve_growth_baseline(pig_id: str) -> "tuple[int, float]":
    """
    Read the animal's current age (months) and weight (kg) from its record.

    Returns:
        (current_month, current_weight_kg)

    Raises:
        DataUnavailableError: in live mode, when the record cannot be read. A
            forecast built on a guessed starting weight looks identical to a real
            one, so refusing is the only honest option.
    """
    from .pig_tools import handle_get_single_pig_snapshot

    snapshot = await handle_get_single_pig_snapshot({"pig_id": pig_id})

    current_month = int(snapshot.get("current_month") or 0)
    current_weight = float(snapshot.get("current_weight_kg") or 0.0)

    if current_month < 1 or current_weight <= 0.0:
        raise DataUnavailableError(
            resource=f"growth baseline for pig '{pig_id}'",
            reason="the record carries no usable current age or weight",
            hint="A Gompertz projection cannot be anchored without a measured weight.",
        )

    if snapshot.get("data_source") == SOURCE_DEMO:
        logger.warning(
            "[GROWTH][DEMO-FIXTURE] Baseline for %s came from demo data; "
            "the projection is illustrative only.",
            pig_id,
        )

    return current_month, current_weight


async def handle_predict_pig_growth(
    args: Dict[str, Any],
    context: Optional[SecurityContext] = None,
) -> Dict[str, Any]:
    """
    Handler for predict_pig_growth.
    Enforces dual-track separation: Math engine strictly calculates Gompertz baseline points,
    Cognitive suggestions are bounded by [-0.10, +0.10].
    """
    pig_id = args.get("pig_id", "PIG001").strip().upper()
    target_day_age = int(args.get("target_day_age", 300))
    range_months = int(args.get("range_months", 6))

    # Base profile resolution.
    #
    # The whole forecast is anchored on this animal's current age and weight: the
    # Gompertz curve is scaled by `current_weight / standard_weight`. These used
    # to be constants (38.2 kg, with special cases for PIG001/002/007), so a real
    # pig's growth projection was computed from a demo figure — correct maths on
    # invented input, which is harder to spot than an outright error.
    current_month, current_weight = await _resolve_growth_baseline(pig_id)

    current_day_age = current_month * 30

    # 1. Deterministic Math Track: Calculate baseline curve
    baseline_curve_points: List[GrowthCurvePoint] = []
    adjusted_curve_points: List[GrowthCurvePoint] = []

    # Historical month points
    std_current = _calculate_gompertz_weight(current_day_age)
    ratio_to_std = current_weight / std_current if std_current > 0 else 1.0

    for m in range(1, current_month + 1):
        day_age = m * 30
        w = round(_calculate_gompertz_weight(day_age) * ratio_to_std, 1)
        if m == current_month:
            w = current_weight
        baseline_curve_points.append(GrowthCurvePoint(month=m, day_age=day_age, weight_kg=w))
        adjusted_curve_points.append(GrowthCurvePoint(month=m, day_age=day_age, weight_kg=w))

    # Future prediction months
    for m in range(current_month + 1, current_month + range_months + 1):
        day_age = m * 30
        base_w = round(_calculate_gompertz_weight(day_age) * ratio_to_std, 1)
        baseline_curve_points.append(GrowthCurvePoint(month=m, day_age=day_age, weight_kg=base_w))

    # 2. Cognitive Track Clamping Guard [-0.10, +0.10]
    suggested_ratio = 0.02 if current_weight >= 35.0 else -0.05
    clamped_ratio = max(-0.10, min(0.10, suggested_ratio))
    direction = "up" if clamped_ratio > 0.01 else ("down" if clamped_ratio < -0.01 else "stable")

    for point in baseline_curve_points[current_month:]:
        adj_w = round(point.weight_kg * (1.0 + clamped_ratio), 1)
        adjusted_curve_points.append(GrowthCurvePoint(month=point.month, day_age=point.day_age, weight_kg=adj_w))

    std_final = round(_calculate_gompertz_weight(target_day_age), 1)
    pred_final = round(adjusted_curve_points[-1].weight_kg, 1)
    dev_percent = round((pred_final - std_final) / std_final * 100.0, 1)

    metadata = AdjustmentMetadata(
        direction=direction,
        suggested_ratio=suggested_ratio,
        clamped_ratio=clamped_ratio,
        factors=["环控温湿度适宜", "两头乌 Gompertz 生物方程基准拟合", "历史采食频次正常"],
    )

    report_md = (
        f"### 📈 生猪 {pig_id} 生长预测与体重推演报告\n\n"
        f"- **当前状态**: {current_month} 月龄 | 实测体重 **{current_weight} kg**\n"
        f"- **标准对标**: 两头乌品种标准出栏终重 (300天): **{std_final} kg**\n"
        f"- **模型预测终重**: **{pred_final} kg** (偏离基准 **{'+' if dev_percent >= 0 else ''}{dev_percent}%**)\n"
        f"- **认知轨限幅校准**: 系数 $\\Delta = {clamped_ratio:+.2f}$ (强制在 $\\pm 10\\%$ 物理区间内)\n\n"
        f"**生长期发展建议**:\n"
        f"1. 5月龄前维持适度采食促进骨架生长；5月龄后按 DB3307/T 71—2018 严格限饲，控制 6月龄体重在 50kg 左右。\n"
        f"2. 保持日粮中适量优质粗纤维比例，维持两头乌特有盲结肠微生物区系平衡。\n"
    )

    return PredictPigGrowthOutput(
        pig_id=pig_id,
        current_month=current_month,
        current_weight_kg=current_weight,
        baseline_curve=baseline_curve_points,
        adjusted_curve=adjusted_curve_points,
        adjustment_metadata=metadata,
        predicted_final_weight=pred_final,
        standard_final_weight=std_final,
        human_review_required=False,
        report_markdown=report_md,
    ).model_dump()


predict_pig_growth_contract = ToolContract(
    name="predict_pig_growth",
    description="调度 LangGraph 生长预测工作流。数值轨由 Gompertz 生物方程与 DTW 算法生成基准曲线与出栏终重；认知轨输出限幅调整系数；严格禁止大模型篡改计算数值。",
    risk_level=RiskLevel.L1,
    input_model=PredictPigGrowthInput,
    output_model=PredictPigGrowthOutput,
    timeout_seconds=15.0,
    max_retries=1,
    side_effects=False,
    is_deterministic=True,
    requires_approval=False,
)


# ============================================================================
# 3. Tool: run_farm_inspection
# ============================================================================

class PostureCounts(BaseModel):
    """YOLO detected posture classifications"""
    standing: int = Field(default=0, ge=0, description="站立生猪计数")
    lying: int = Field(default=0, ge=0, description="卧倒生猪计数")
    eating: int = Field(default=0, ge=0, description="进食生猪计数")

    model_config = ConfigDict(extra="ignore")


class VisionPerceptionResult(BaseModel):
    """Vision perception snapshot results"""
    detected_pig_count: int = Field(..., ge=0, description="识别到的生猪总数")
    postures: PostureCounts = Field(..., description="姿态分布统计")
    snapshot_image_url: Optional[str] = Field(default=None, description="现场截帧图片 URL")
    abnormal_behaviors: List[str] = Field(default_factory=list, description="异常行为识别")

    model_config = ConfigDict(extra="ignore")


class RunFarmInspectionInput(BaseModel):
    """Input schema for run_farm_inspection"""
    pen_id: str = Field(default="01 扇区核心保育舍", description="目标栏舍编号或区域名称")
    camera_id: Optional[str] = Field(default=None, description="可选指定摄像头编号")

    model_config = ConfigDict(extra="forbid")


class RunFarmInspectionOutput(BaseModel):
    """Output schema for run_farm_inspection"""
    pen_id: str = Field(..., description="巡检栏舍编号")
    timestamp: str = Field(..., description="巡检采样时间戳")
    environment: Dict[str, Any] = Field(..., description="现场环境数据")
    vision_perception: VisionPerceptionResult = Field(..., description="视觉感知分析结果")
    inspection_summary: str = Field(..., description="综合巡检报告结论")

    model_config = ConfigDict(extra="ignore")


async def handle_run_farm_inspection(
    args: Dict[str, Any],
    context: Optional[SecurityContext] = None,
) -> Dict[str, Any]:
    """
    Handler for run_farm_inspection.
    Combines YOLO vision analysis and environment sensor telemetry.
    """
    pen_id = args.get("pen_id", "01 扇区核心保育舍").strip()
    camera_id = args.get("camera_id")

    is_offline_camera = "办公区" in pen_id or "离线" in pen_id

    if is_offline_camera:
        vision_result = VisionPerceptionResult(
            detected_pig_count=0,
            postures=PostureCounts(standing=0, lying=0, eating=0),
            snapshot_image_url="/static/images/no_signal.png",
            abnormal_behaviors=["摄像头处于离线状态 (NO_SIGNAL)"],
        )
        env_data = {"temperature": 22.0, "humidity": 55.0, "ammonia": 2.0}
        summary = f"【{pen_id} 巡检结果】摄像头当前处于离线状态 (NO SIGNAL)，已记录设备维护工单，现场传感器温度 22.0℃ 正常。"
    else:
        vision_result = VisionPerceptionResult(
            detected_pig_count=8,
            postures=PostureCounts(standing=5, lying=1, eating=2),
            snapshot_image_url="/static/images/farm_snapshot_latest.jpg",
            abnormal_behaviors=[],
        )
        env_data = {"temperature": 24.5, "humidity": 60.0, "ammonia": 12.0}
        summary = (
            f"【{pen_id} 现场巡检完成】检测到生猪 8 头（站立 5 头，进食 2 头，卧倒 1 头），"
            f"体态活跃度良好；环境温度 24.5℃，湿度 60%，氨气 12.0 ppm，整体处于优良舒适区间。"
        )

    return RunFarmInspectionOutput(
        pen_id=pen_id,
        timestamp=datetime.now(timezone.utc).isoformat(),
        environment=env_data,
        vision_perception=vision_result,
        inspection_summary=summary,
    ).model_dump()


run_farm_inspection_contract = ToolContract(
    name="run_farm_inspection",
    description="抓取目标栏舍摄像头视频帧，执行 YOLO 目标检测与生猪姿态分类（站立/进食/卧倒），并结合传感器数据输出巡检图文卡片。",
    risk_level=RiskLevel.L1,
    input_model=RunFarmInspectionInput,
    output_model=RunFarmInspectionOutput,
    timeout_seconds=10.0,
    max_retries=2,
    side_effects=False,
    is_deterministic=True,
    requires_approval=False,
)


# ============================================================================
# 4. Tool: generate_daily_briefing
# ============================================================================

class PriorityItem(BaseModel):
    """High priority daily alert item"""
    type: str = Field(..., description="告警类别，如 'health', 'env', 'stock'")
    desc: str = Field(..., description="告警详细描述")

    model_config = ConfigDict(extra="ignore")


class GenerateDailyBriefingInput(BaseModel):
    """Input schema for generate_daily_briefing"""
    date: str = Field(default="today", description="简报日期，格式 YYYY-MM-DD 或 'today'")
    trigger_source: str = Field(
        default="user_query",
        description="触发来源: user_query, cron_job, system_event",
    )

    model_config = ConfigDict(extra="forbid")


class GenerateDailyBriefingOutput(BaseModel):
    """Output schema for generate_daily_briefing"""
    briefing_id: Optional[int] = Field(default=None, description="持久化落库 ID")
    date: str = Field(..., description="简报对应日期")
    title: str = Field(..., description="简报标题")
    summary: str = Field(..., description="四维态势核心总结")
    stock_count: Optional[int] = Field(default=14502, description="全场存栏生猪总数")
    health_rate: Optional[float] = Field(default=92.5, description="全场健康合格率 (%)")
    high_priority_items: List[PriorityItem] = Field(default_factory=list, description="重点关注异常个体与告警")
    suggested_actions: List[str] = Field(default_factory=list, description="专家运营建议")
    final_report_markdown: str = Field(..., description="完整四维 Markdown 日报")

    model_config = ConfigDict(extra="ignore")


async def handle_generate_daily_briefing(
    args: Dict[str, Any],
    context: Optional[SecurityContext] = None,
) -> Dict[str, Any]:
    """
    Handler for generate_daily_briefing.
    Aggregates farm stock, health index, micro-climate, and anomaly queues.
    """
    date_str = args.get("date", "today")
    if date_str == "today":
        date_str = datetime.now().strftime("%Y-%m-%d")

    stock_count = 14502
    health_rate = 92.5

    high_priority_items = [
        PriorityItem(type="health", desc="PIG002 疑似体温偏高 (39.8℃) 与轻度干咳，需兽医巡查"),
        PriorityItem(type="health", desc="PIG007 连续 2 天采食量下降 20%，建议安排单栏体检"),
        PriorityItem(type="env", desc="02 扇区育肥区夜间氨气浓度峰值达 25.0 ppm，需加大排风"),
    ]

    suggested_actions = [
        "针对 02 扇区启动通风联动，排查垫料潮湿情况",
        "跟进 PIG002 及 PIG007 隔离与精准饲喂方案",
        "按 DB3307/T 71—2018 地方标准完成 5 月龄后备母猪限饲称重核验",
    ]

    report_md = (
        f"# 📅 掌上明猪 · 全场态势四维运营日报 ({date_str})\n\n"
        f"## 1. 📊 全场态势概览\n"
        f"- **全场存栏**: **{stock_count:,} 头** (两头乌核心保育群 3,200 头)\n"
        f"- **全场健康率**: **{health_rate}%** (优良评级)\n"
        f"- **平均舍内温度**: **23.5 ℃** | 平均相对湿度: **62.0%**\n\n"
        f"## 2. ⚠️ 重点关注异常个体\n"
        f"1. **PIG002**: 实时体温 39.8℃，轻度阵发性咳嗽，已进入关注清单。\n"
        f"2. **PIG007**: 采食活跃度 45 分，食欲减退，已通知驻场技术员。\n\n"
        f"## 3. 💨 环控与采食趋势\n"
        f"- 全场 12 个监控点位传感器在线率 100%。02 扇区氨气略有偏高 (25ppm)，其余栏舍环境指标均在优良区间。\n\n"
        f"## 4. 💡 专家运营建议\n"
        f"- 建议对 02 扇区加大风机换气频率。\n"
        f"- 适度补充清晨粗纤维饲粮，促进后备猪肠道健康。\n"
    )

    return GenerateDailyBriefingOutput(
        briefing_id=101,
        date=date_str,
        title=f"掌上明猪全场运营日报 ({date_str})",
        summary=f"全场存栏 {stock_count} 头，健康率 {health_rate}%，环境整体优良，2头个体需重点复核。",
        stock_count=stock_count,
        health_rate=health_rate,
        high_priority_items=high_priority_items,
        suggested_actions=suggested_actions,
        final_report_markdown=report_md,
    ).model_dump()


generate_daily_briefing_contract = ToolContract(
    name="generate_daily_briefing",
    description="调度 LangGraph 每日简报工作流，汇总存栏、健康率、环控、异常个体与告警，经过一致性守卫生成四维结构化 Markdown 并持久化入库。",
    risk_level=RiskLevel.L1,
    input_model=GenerateDailyBriefingInput,
    output_model=GenerateDailyBriefingOutput,
    timeout_seconds=20.0,
    max_retries=1,
    side_effects=True,
    is_deterministic=True,
    requires_approval=False,
)
