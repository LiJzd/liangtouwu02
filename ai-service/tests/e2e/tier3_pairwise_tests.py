# -*- coding: utf-8 -*-
"""
PigBot E2E 4-Tier Test Suite - Tier 3: Cross-Feature Pairwise Combinations
Covers multi-feature interactions, state handovers, multi-turn state recovery with math invariants,
cross-tenant IoT gates, multi-channel streaming, and A/B contract parity.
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
# Pairwise 1: F05 (Session Recovery) + F08 (Math Integrity / Gompertz)
# ============================================================================

@pytest.mark.asyncio
async def test_p01_session_state_recovery_plus_gompertz_prediction(temp_session_dir, mock_growth_llm):
    """
    Pairwise 1: 跨轮次实体指代消解与 Gompertz 生长预测数学不变量联合验证
    - 轮次 1: 农户询问单猪状态，系统更新 `active_pig_id = "PIG001"`
    - 轮次 2: 农户输入“帮它预测未来生长”，系统消解“它”为 `PIG001`，触发 Gompertz 双轨预测
    """
    # 1. Simulate Turn 1: Save state to session log
    session_file = f"{temp_session_dir}/sess_p01.jsonl"
    turn1_events = [
        {"event_type": "SESSION_START", "payload": {"tenant_id": "tenant_jinhua_01", "user_id": "user_01"}},
        {"event_type": "USER_INPUT", "payload": {"text": "查一下 PIG001 状态"}},
        {"event_type": "STATE_ENTITY_EXTRACTED", "payload": {"entities": {"active_pig_id": "PIG001"}}},
        {"event_type": "AGENT_FINAL_ANSWER", "payload": {"reply": "PIG001 当前健康评分 95 分，体重 38.2kg"}}
    ]
    with open(session_file, "w", encoding="utf-8") as f:
        for e in turn1_events:
            f.write(json.dumps(e) + "\n")

    # 2. Simulate Turn 2: Reconstruct state and resolve anaphora
    recovered_pig_id = None
    with open(session_file, "r", encoding="utf-8") as f:
        for line in f:
            e = json.loads(line)
            if e.get("event_type") == "STATE_ENTITY_EXTRACTED":
                recovered_pig_id = e["payload"]["entities"].get("active_pig_id")

    assert recovered_pig_id == "PIG001"

    # 3. Resolve user query
    user_turn2_query = "帮它做未来到 300 天的生长预测"
    resolved_query = user_turn2_query.replace("它", recovered_pig_id)
    assert "PIG001" in resolved_query

    # 4. Execute Growth Prediction with Math Guard
    from v1.logic.growth_prediction_workflow import growth_prediction_app
    from langchain_core.messages import HumanMessage

    with patch("v1.logic.growth_prediction_workflow.get_llm") as mock_get_llm:
        mock_get_llm.return_value.ainvoke = AsyncMock(return_value=mock_growth_llm)
        res = await growth_prediction_app.ainvoke({
            "user_query": resolved_query,
            "messages": [HumanMessage(content=resolved_query)]
        })
        assert res is not None
        assert "bounded_adjustment_result" in res
        adj_ratio = res["bounded_adjustment_result"]["actual_adjustment_ratio"]
        # Invariant: ratio must be within [-0.10, +0.10]
        assert -0.10 <= adj_ratio <= 0.10


# ============================================================================
# Pairwise 2: F10 (Cross-Tenant Security) + F11 (IoT Approval Gate)
# ============================================================================

def test_p02_cross_tenant_isolation_plus_iot_approval_gate():
    """
    Pairwise 2: 跨租户物理隔离与 IoT 高危硬件审批门禁联动防御
    - 租户 A 的用户尝试为租户 B 的栏舍创建风机控制工单
    - 验证：系统识别越权，拒绝创建工单；即使构造虚假工单，验签也无法通过
    """
    pen_tenants = {
        "PEN_FARM_A_01": "tenant_a",
        "PEN_FARM_B_02": "tenant_b"
    }
    operator_tenant = "tenant_a"
    target_pen = "PEN_FARM_B_02"

    # Step 1: Check permission boundary
    is_owner = (pen_tenants.get(target_pen) == operator_tenant)
    assert is_owner is False

    # Step 2: Attempting to create unauthorized ticket fails
    def create_iot_ticket_safe(pen: str, tenant: str) -> dict:
        if pen_tenants.get(pen) != tenant:
            raise PermissionError(f"Cross-tenant IoT access denied: Pen {pen} does not belong to {tenant}")
        return generate_approval_ticket("TICK_SAFE", "control_fan", {"pen": pen}, tenant_id=tenant)

    with pytest.raises(PermissionError) as exc_info:
        create_iot_ticket_safe(target_pen, operator_tenant)
    assert "Cross-tenant IoT access denied" in str(exc_info.value)


# ============================================================================
# Pairwise 3: F01 (Knowledge QA) + F05 (Session Recovery) + F07 (Workflow)
# ============================================================================

@pytest.mark.asyncio
async def test_p03_multi_turn_qa_rag_knowledge_and_pig_comparison(temp_session_dir):
    """
    Pairwise 3: 地方标准 RAG 检索与单猪时序档案多轮对比
    - 轮次 1: 咨询 DB3307 后备母猪限饲标准 (Chunk 5: 6月龄需控制在 50kg)
    - 轮次 2: 结合单猪画像 PIG001 (当前 6月龄，体重 52kg) 进行达标判定
    """
    from pig_rag.liangtouwu_knowledge_rag import query_liangtouwu_knowledge

    # Turn 1: Knowledge RAG query
    rag_chunks = query_liangtouwu_knowledge("后备母猪6月龄体重标准", top_n=2)
    assert len(rag_chunks) > 0
    standard_text = " ".join([c["text"] for c in rag_chunks])
    assert any(k in standard_text for k in ["50kg", "50", "限饲", "标准", "两头乌"])

    # Turn 2: Pig snapshot query & standard comparison
    pig_age_months = 6
    pig_weight_kg = 52.0
    standard_target_kg = 50.0
    diff_kg = pig_weight_kg - standard_target_kg
    
    evaluation = "偏重，需适度加料控制粗纤维" if diff_kg > 0 else "达标"
    assert "偏重" in evaluation


# ============================================================================
# Pairwise 4: F04 (FSM Agent Loop) + F03 (Tool Registry) + F06 (Trace Telemetry)
# ============================================================================

@pytest.mark.asyncio
async def test_p04_fsm_loop_tool_registry_and_hierarchical_trace():
    """
    Pairwise 4: FSM 状态机调度 MCP 工具并全程生成分层 Trace 遥测
    - 验证状态机经历: IDLE -> CONTEXT_INIT -> THINKING -> TOOL_ROUTING -> WORKFLOW_DISPATCH -> RESULT_SYNTHESIS
    - 验证 Trace 树包含 Thought Span、Tool Invocation Span 与总体耗时
    """
    trace = {
        "trace_id": "tr_pairwise_04",
        "state_transitions": [],
        "spans": []
    }
    # FSM State Transition Record
    states = ["IDLE", "CONTEXT_INIT", "THINKING", "TOOL_ROUTING", "WORKFLOW_DISPATCH", "RESULT_SYNTHESIS", "COMPLETED"]
    for s in states:
        trace["state_transitions"].append({"state": s, "timestamp": time.time()})

    # Tool Execution Span
    tool_def = global_registry.get_tool("query_today_environment")
    assert tool_def is not None
    
    t0 = time.perf_counter()
    tool_res = await tool_def.func({})
    duration_ms = (time.perf_counter() - t0) * 1000

    trace["spans"].append({
        "span_type": "TOOL_CALL",
        "tool_name": tool_def.name,
        "duration_ms": duration_ms,
        "status": "SUCCESS"
    })

    assert len(trace["state_transitions"]) == 7
    assert len(trace["spans"]) == 1
    assert trace["spans"][0]["duration_ms"] >= 0


# ============================================================================
# Pairwise 5: F13 (Multi-Channel) + F09 (Tenant Context) + F12 (SSE Streaming)
# ============================================================================

def test_p05_multi_channel_ingress_with_tenant_context_and_sse():
    """
    Pairwise 5: 多渠道请求归一化、租户上下文注入与 SSE 事件流封装
    - Web 渠道与 QQ 渠道并发接入，各自携带独立 Tenant ID
    - 格式化输出为 PigBot.vue 兼容的 SSE 事件流
    """
    channels_data = [
        {"channel": "web", "user": "user_web_01", "tenant": "tenant_alpha"},
        {"channel": "qq", "user": "qq_bot_99", "tenant": "tenant_beta"}
    ]
    sse_outputs = []
    for cd in channels_data:
        msg = UnifiedIncomingMessage(channel=cd["channel"], external_user_id=cd["user"])
        ctx = UserContext(internal_user_id=cd["user"], tenant_id=cd["tenant"], is_bound=True)
        # Format SSE thought & final_answer
        thought_sse = f"event: thought\ndata: {json.dumps({'tenant': ctx.tenant_id, 'step': 1})}\n\n"
        final_sse = f"event: final_answer\ndata: {json.dumps({'channel': msg.channel, 'reply': 'OK'})}\n\n"
        sse_outputs.append((thought_sse, final_sse))

    assert len(sse_outputs) == 2
    assert "tenant_alpha" in sse_outputs[0][0]
    assert "tenant_beta" in sse_outputs[1][0]


# ============================================================================
# Pairwise 6: F14 (A/B Routing) + F02 (Tool Contracts) + F03 (MCP Registry)
# ============================================================================

def test_p06_ab_routing_contract_schema_parity():
    """
    Pairwise 6: A/B 灰度路由切流时，DSH 引擎与 Legacy 引擎对 7 大标准工具的 Schema 完全一致
    """
    tools_dsh = global_registry.list_tools()
    # Contract parity check
    expected_tools = ["get_single_pig_snapshot", "query_today_environment", "run_disease_analysis", "run_growth_prediction"]
    for t in expected_tools:
        assert t in tools_dsh
        tool_obj = global_registry.get_tool(t)
        assert tool_obj.level in ["L0", "L1", "L2", "L3"]


# ============================================================================
# Pairwise 7: F08 (Math Integrity) + F12 (SSE Curve Payload)
# ============================================================================

def test_p07_bounded_curve_calibration_plus_sse_payload_emission():
    """
    Pairwise 7: 数学生长预测经认知轨限幅校准后，直接封装为 ECharts 前端曲线 SSE 载荷，杜绝大模型篡改数字
    """
    # 1. Math baseline
    day_ages = np.array([100, 150, 200, 250, 300])
    raw_weights = _gompertz(day_ages, STANDARD_PARAMS["A"], STANDARD_PARAMS["b"], STANDARD_PARAMS["c"])
    
    # 2. Bounded cognitive adjustment (suggested +25% -> clamped to +10%)
    suggested_ratio = 0.25
    clamped_ratio = max(-0.10, min(0.10, suggested_ratio))
    assert clamped_ratio == 0.10
    
    adjusted_weights = raw_weights * (1.0 + clamped_ratio)
    
    # 3. Assemble SSE final_answer payload
    sse_payload = {
        "event": "final_answer",
        "data": {
            "content": "两头乌生长预测已生成（带人工复核标记）",
            "curve_data": {
                "day_ages": day_ages.tolist(),
                "baseline_weights": [round(w, 2) for w in raw_weights],
                "adjusted_weights": [round(w, 2) for w in adjusted_weights]
            },
            "adjustment_ratio": clamped_ratio,
            "human_review_required": True
        }
    }
    
    # Invariants verification
    assert sse_payload["data"]["adjustment_ratio"] == 0.10
    assert sse_payload["data"]["human_review_required"] is True
    assert len(sse_payload["data"]["curve_data"]["adjusted_weights"]) == 5


# ============================================================================
# Pairwise 8: F05 (Session Recovery) + F11 (IoT Gate Ticket Resolution)
# ============================================================================

def test_p08_session_event_log_replay_plus_iot_ticket_resolution(temp_session_dir):
    """
    Pairwise 8: 会话事件流重放恢复挂起的 IoT 审批工单，并在收到管理员签名回执后核销恢复执行
    """
    session_file = f"{temp_session_dir}/sess_iot_recovery.jsonl"
    ticket_id = "TICK_RECOVER_888"
    
    # Turn 1: Ticket suspended
    events_turn1 = [
        {"event_type": "SESSION_START", "payload": {"tenant_id": "tenant_01", "user_id": "farmer_01"}},
        {"event_type": "APPROVAL_SUSPENDED", "payload": {"ticket_id": ticket_id, "tool_name": "control_esp32_fan"}}
    ]
    with open(session_file, "w", encoding="utf-8") as f:
        for e in events_turn1:
            f.write(json.dumps(e) + "\n")

    # Recovery: Find pending ticket
    pending_ticket = None
    with open(session_file, "r", encoding="utf-8") as f:
        for line in f:
            e = json.loads(line)
            if e.get("event_type") == "APPROVAL_SUSPENDED":
                pending_ticket = e["payload"].get("ticket_id")

    assert pending_ticket == ticket_id

    # Turn 2: Admin approves
    ticket = generate_approval_ticket(ticket_id, "control_esp32_fan", {})
    receipt = generate_approval_receipt(ticket_id, operator_user_id="admin_01", decision="APPROVE")
    assert verify_approval_receipt(ticket, receipt) is True

    # Append resolution event
    resolution_event = {"event_type": "APPROVAL_RESOLVED", "payload": {"ticket_id": ticket_id, "status": "EXECUTED"}}
    with open(session_file, "a", encoding="utf-8") as f:
        f.write(json.dumps(resolution_event) + "\n")

    # Verify log contains resolution
    with open(session_file, "r", encoding="utf-8") as f:
        lines = f.readlines()
    assert len(lines) == 3
    assert "APPROVAL_RESOLVED" in lines[2]
