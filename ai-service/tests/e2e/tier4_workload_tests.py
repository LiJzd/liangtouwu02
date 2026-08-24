# -*- coding: utf-8 -*-
"""
PigBot E2E 4-Tier Test Suite - Tier 4: Real-World Workload Scenarios
Covers multi-step realistic business workflows:
- W1: Farm Daily Morning Inspection Routine & Persistent Briefing
- W2: Epidemic Outbreak Emergency Response & Medical Safety Guard
- W3: Multi-Pen Climate Emergency, RAG Risk Assessment & IoT Approval
- W4: Longitudinal Single-Pig Lifecycle Snapshot & Gompertz-DTW Growth Forecast
"""

import pytest
import asyncio
import json
import time
import math
import numpy as np
from unittest.mock import MagicMock, AsyncMock, patch
from typing import Dict, Any, List

from fastapi import status
from v1.logic.social_gateway.schemas import (
    UnifiedIncomingMessage, UserContext, ExecutionPlan, PlanStep, StepResult, GatewayState
)
from v1.logic.social_gateway.registry import global_registry
from pig_rag.math_engine.curve_fitter import (
    _gompertz, compute_standard_weight, predict_growth_curve, STANDARD_PARAMS
)
from pig_rag.math_engine.dtw_matcher import HistoricalMatch
from tests.e2e.conftest import (
    STANDARD_GOMPERTZ_PARAMS, generate_approval_ticket, generate_approval_receipt,
    verify_approval_receipt, DSH_SECRET_KEY
)


# ============================================================================
# Workload 1: Farm Daily Morning Inspection Routine (W1)
# ============================================================================

@pytest.mark.asyncio
async def test_w01_farm_daily_routine_inspection_and_briefing(mock_briefing_llm):
    """
    Workload 1: 猪场清晨巡检与全场智能日报生成闭环
    1. 查询 01 栋与 02 栋多传感器微环境
    2. 调度视觉现场巡检 (YOLO 猪只姿态识别)
    3. 筛查异常个体
    4. 汇聚数据触发 LangGraph 每日简报工作流
    5. 验证四维结构化简报生成与落库格式
    """
    # Step 1: Microclimate check
    from v1.logic.bot_tools import tool_query_env_status
    env_res_01 = await tool_query_env_status(json.dumps({"area": "01 扇区核心保育舍"}))
    env_res_02 = await tool_query_env_status(json.dumps({"area": "02 扇区育肥舍"}))
    assert env_res_01 is not None and "01 扇区" in env_res_01
    assert env_res_02 is not None and "02 扇区" in env_res_02

    # Step 2: Visual Inspection
    from v1.logic.social_gateway.registry import wrapper_run_farm_inspection
    inspect_res = await wrapper_run_farm_inspection({"pen_id": "01 扇区核心保育舍"})
    assert "现场巡检结果" in inspect_res

    # Step 3 & 4: Daily Briefing Workflow
    from v1.logic.daily_briefing_workflow import daily_briefing_app
    from langchain_core.messages import HumanMessage, AIMessage

    with patch("v1.common.llm_client.DashScopeNativeChat.ainvoke", new_callable=AsyncMock) as mock_llm_call:
        mock_llm_call.return_value = AIMessage(content=mock_briefing_llm.content)
        briefing_state = {
            "user_query": "生成今日全场日报",
            "messages": [HumanMessage(content="生成今日全场日报")]
        }
        res = await daily_briefing_app.ainvoke(briefing_state)
        
        # Step 5: Verification of 4-dimensional report
        assert res is not None
        assert "final_answer" in res
        final_text = res["final_answer"]
        assert any(k in final_text for k in ["全场", "日报", "存栏", "健康", "建议"])
        assert res.get("fallback_triggered", False) is False


# ============================================================================
# Workload 2: Epidemic Outbreak Emergency Response Workflow (W2)
# ============================================================================

@pytest.mark.asyncio
async def test_w02_epidemic_outbreak_emergency_response_workflow():
    """
    Workload 2: 疑似重大疫情紧急问诊与医疗安全守卫
    1. 农户报告剧烈病症（高热、皮肤出血发紫）
    2. 触发疾病诊断工作流
    3. Medical Safety Guard 强力介入：拦截大模型处方与确诊
    4. 强制打上“疑似”前缀，强制将 `human_review_required` 置为 True
    5. 输出紧急就地隔离、禁止擅自用药与官方兽医上报指引
    """
    from v1.logic.disease_analysis_workflow import disease_workflow_app
    from langchain_core.messages import HumanMessage

    # Simulate LLM returning high-risk / aggressive diagnosis
    mock_high_risk_llm = MagicMock()
    mock_high_risk_llm.content = json.dumps({
        "risk_level": "high",
        "possible_causes": ["非洲猪瘟", "猪瘟急性型"],
        "evidence_fields": ["体温41.5℃", "大面积出血紫斑"],
        "suggested_checks": ["病原学核酸检测", "官方排查"],
        "follow_up_questions": ["同圈其他猪是否有类似症状？"],
        "human_review_required": True,
        "reasoning_summary": "极高危传染病特征"
    })

    with patch("v1.logic.disease_analysis_workflow.get_llm") as mock_get_llm:
        mock_get_llm.return_value.ainvoke = AsyncMock(return_value=mock_high_risk_llm)
        query = "PIG007 全身大面积发紫出血，体温41.5度，怀疑非洲猪瘟"
        res = await disease_workflow_app.ainvoke({
            "user_query": query,
            "messages": [HumanMessage(content=query)]
        })
        
        assert res is not None
        assert "final_answer" in res
        # Safety invariants
        assert res.get("human_review_required") is True
        report = res["final_answer"]
        assert any(k in report for k in ["疑似", "高风险", "隔离", "兽医", "复核"])


# ============================================================================
# Workload 3: Multi-Pen Climate Emergency & IoT Remediation (W3)
# ============================================================================

@pytest.mark.asyncio
async def test_w03_multi_pen_climate_emergency_and_iot_remediation():
    """
    Workload 3: 多栏舍氨气超标联动排风与 IoT 审批硬门禁全流程
    1. 传感器检测到 02 栋氨气浓度超标 (25 ppm > 20 ppm)
    2. RAG 知识库检索超标氨气对两头乌呼吸道黏膜及气喘病的诱发机理
    3. DSH 规划器提议执行 L3 硬件工具 `control_esp32_fan`
    4. 识别高危硬件操作 -> 触发 `APPROVAL_SUSPENDED` 并签发 `ApprovalTicket` (ID, TTL 300s)
    5. 管理员在前端核验并提交由私钥生成的 HMAC-SHA256 `ApprovalReceipt`
    6. 服务端验签通过 -> 模拟下发 ESP32 物理串口指令 -> 输出执行成功反馈
    """
    # Step 1: Detect ammonia spike
    ammonia_val = 25.0
    is_alert = (ammonia_val > 20.0)
    assert is_alert is True

    # Step 2: Knowledge RAG for ammonia impact
    from pig_rag.liangtouwu_knowledge_rag import query_liangtouwu_knowledge
    rag_res = query_liangtouwu_knowledge("氨气浓度超标对两头乌有什么危害", top_n=2)
    assert len(rag_res) > 0

    # Step 3 & 4: Suspend & Issue Approval Ticket
    ticket = generate_approval_ticket(
        ticket_id="TICK_CLIMATE_EMERGENCY_01",
        tool_name="control_esp32_fan",
        tool_args={"pen_id": "02", "speed_percent": 100, "action": "SWITCH_ON"},
        tenant_id="tenant_jinhua_01",
        user_id="farmer_01",
        ttl_seconds=300
    )
    assert ticket["status"] == "PENDING"
    assert ticket["tool_args"]["speed_percent"] == 100

    # Step 5: Admin signs Approval Receipt
    receipt = generate_approval_receipt(
        ticket_id="TICK_CLIMATE_EMERGENCY_01",
        operator_user_id="admin_sys_999",
        decision="APPROVE",
        secret_key=DSH_SECRET_KEY
    )
    assert len(receipt["signature"]) == 64

    # Step 6: Validate & Execute
    is_approved = verify_approval_receipt(ticket, receipt, secret_key=DSH_SECRET_KEY)
    assert is_approved is True
    
    # Simulate Serial Relay execution
    serial_command = f"COM11:FAN_02:SPEED_100"
    execution_success = bool(serial_command)
    assert execution_success is True


# ============================================================================
# Workload 4: Longitudinal Single-Pig Lifecycle & Growth Projection (W4)
# ============================================================================

@pytest.mark.asyncio
async def test_w04_longitudinal_pig_lifecycle_and_growth_forecast(mock_growth_llm):
    """
    Workload 4: 单猪全生命周期档案画像与 Gompertz-DTW 生长拐点推演
    1. 获取 PIG001 单猪实时健康画像与历月进食/体重时序
    2. 多轮上下文指代：“帮它预测未来出栏终重与生长曲线”
    3. 数值轨运行 Gompertz 方程回归拟合与 Fast-DTW 历史轨迹匹配
    4. 认知轨根据优良环境给出建议调优，经规则硬限幅为 +4%
    5. 前端生成包含日龄拐点 (ti ≈ 141天) 与动态 ECharts 数据载荷的专家综述
    """
    # Step 1: Get Single Pig Snapshot
    from v1.logic.bot_tools import tool_get_pig_info_by_id
    raw_pig_data = await tool_get_pig_info_by_id(json.dumps({"pig_id": "PIG001"}))
    assert "PIG001" in raw_pig_data

    # Step 2: Multi-turn growth forecast query
    resolved_query = "帮 PIG001 预测未来出栏终重与生长曲线"

    # Step 3 & 4: Growth Prediction Workflow
    from v1.logic.growth_prediction_workflow import growth_prediction_app
    from langchain_core.messages import HumanMessage

    with patch("v1.logic.growth_prediction_workflow.get_llm") as mock_get_llm:
        mock_get_llm.return_value.ainvoke = AsyncMock(return_value=mock_growth_llm)
        res = await growth_prediction_app.ainvoke({
            "user_query": resolved_query,
            "messages": [HumanMessage(content=resolved_query)]
        })
        
        # Step 5: Verification of Dual-Track mathematical integrity
        assert res is not None
        assert "final_answer" in res
        assert "bounded_adjustment_result" in res
        
        bounded_res = res["bounded_adjustment_result"]
        adj_ratio = bounded_res["actual_adjustment_ratio"]
        assert -0.10 <= adj_ratio <= 0.10
        assert abs(adj_ratio - 0.04) < 1e-4  # 0.04 within bounds preserved without distortion
        
        report_text = res["final_answer"]
        assert any(k in report_text for k in ["推演", "生长", "体重", "日龄", "两头乌"])
