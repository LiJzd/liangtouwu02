# -*- coding: utf-8 -*-
"""
PigBot DSH - Milestone 2 Adversarial Stress Testing & Empirical Challenge Suite
=============================================================================
Adversarially attacks:
1. IoT L3 Hard Gate & Hardware Actuation Prevention:
   - Token forgery, malformed tokens, type confusion attacks
   - Hardware serial isolation verification (mocking serial dispatch to verify zero invocation on suspended calls)
   - Ticket schema integrity (UUID uniqueness, 300s TTL, security context propagation)
2. Gompertz/DTW Parameter Boundary & Mathematical Invariants:
   - Input domain boundary attacks (target_day_age in [60, 400], range_months in [1, 12])
   - Monotonicity invariant: W(t) non-decreasing
   - Biological feasibility bounds: W(t) > 0, W(t) <= A * ratio
   - Cognitive clamping invariant: Delta in [-0.10, +0.10]
   - Extreme input resilience (NaN/Inf resistance)
3. MCP Protocol Adapter & JSON-RPC Robustness:
   - Protocol fuzzing, malformed JSON-RPC, schema violation handling
   - Concurrency stress tests
4. Multi-Tenant Context Isolation:
   - Cross-tenant ticket tampering & context immutability
"""

import asyncio
import json
import math
import os
import sys
import time
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch, MagicMock
import numpy as np
import pytest

# Ensure paths
_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_DSH_DIR = os.path.abspath(os.path.join(_CURRENT_DIR, ".."))
_AI_SERVICE_DIR = os.path.abspath(os.path.join(_CURRENT_DIR, "../.."))

for p in [_AI_SERVICE_DIR, _DSH_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

from tools.contracts import (
    RiskLevel,
    SecurityContext,
    ToolContract,
    ToolResult,
)
from tools.registry import ToolRegistry, global_tool_registry
from tools.mcp_adapter import McpProtocolAdapter
from tools.definitions import (
    control_iot_device_contract,
    handle_control_iot_device,
    predict_pig_growth_contract,
    handle_predict_pig_growth,
    get_single_pig_snapshot_contract,
    query_today_environment_contract,
    query_liangtouwu_knowledge_contract,
    analyze_pig_disease_contract,
    run_farm_inspection_contract,
    generate_daily_briefing_contract,
)
from tools import register_all_default_tools


@pytest.fixture
def fresh_registry(admin_principal):
    """
    Clean ToolRegistry populated with the 8 default tools, acting as ADMIN so
    every risk tier is reachable. Tests probing authorization pass their own
    lower-privilege SecurityContext to execute().
    """
    registry = ToolRegistry(default_security_context=admin_principal)
    register_all_default_tools(registry)
    return registry


@pytest.fixture
def mcp_adapter(fresh_registry):
    return McpProtocolAdapter(registry=fresh_registry)


# ============================================================================
# 1. Adversarial Attacks on IoT High-Risk Approval Gate
# ============================================================================

class TestAdversarialIotApprovalGate:
    """Stress tests and attacks on L3 IoT approval gate and hardware actuation"""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("invalid_token", [
        None,
        "",
        "   ",
        "INVALID_TOKEN_ABC",
        "AUTH_REJECTED_123",
        "TICKET_EXPIRED_999",
        "admin",
        "super_admin",
        "true",
        "1",
        "' OR '1'='1",
        "<script>alert(1)</script>",
        "AUTH_APPROVED",  # missing suffix delimiter
        "TICKET_APPROVAL",  # missing suffix delimiter
    ])
    async def test_unconfirmed_calls_always_suspended_and_never_execute(
        self, fresh_registry, invalid_token
    ):
        """Verify that any invalid token fails gate, returns requires_approval=True, and generates valid ticket"""
        payload = {
            "device_id": "ESP32_Fan_Gateway",
            "action": "SWITCH_ON",
            "params": {"speed_percent": 100},
        }
        if invalid_token is not None:
            payload["approval_token"] = invalid_token

        # TECHNICIAN is authorized for L3, so the request reaches the approval
        # gate and this test isolates *token* validation. Role-based refusal is
        # covered separately by test_unprivileged_role_denied_before_approval_gate.
        context = SecurityContext(
            tenant_id="tenant_alpha",
            user_id="operator_01",
            roles=["operator"],
        )

        with patch("v1.logic.iot_controller.IoTManager.send_command", new_callable=AsyncMock) as mock_send:
            result = await fresh_registry.execute("control_iot_device", payload, context)

            # 1. Must NOT succeed
            assert result.success is False, f"Gate bypassed with invalid token: {invalid_token}"
            # 2. Must require approval
            assert result.requires_approval is True
            assert result.error_code == "APPROVAL_REQUIRED"
            # 3. Must NEVER call hardware serial actuation
            mock_send.assert_not_called()
            # 4. Must generate structured ApprovalTicket
            assert result.approval_ticket is not None
            ticket = result.approval_ticket
            assert ticket["tool_name"] == "control_iot_device"
            assert ticket["device_id"] == "ESP32_Fan_Gateway"
            assert ticket["action"] == "SWITCH_ON"
            assert ticket["requested_by"] == "operator_01"
            assert ticket["tenant_id"] == "tenant_alpha"
            assert ticket["risk_level"] == "L3"
            assert ticket["ticket_id"].startswith("TICKET_")

    @pytest.mark.asyncio
    @pytest.mark.parametrize("unprivileged_role", ["user", "farmer", "viewer", "vet"])
    async def test_unprivileged_role_denied_before_approval_gate(
        self, fresh_registry, unprivileged_role
    ):
        """
        A role outside the control_iot_device whitelist must be refused outright,
        NOT handed an approval ticket. Issuing a ticket to an unauthorized caller
        would create a ticket-spam vector and a social-engineering path
        ("please approve the ticket I just raised").
        """
        payload = {
            "device_id": "ESP32_Fan_Gateway",
            "action": "SWITCH_ON",
            "params": {"speed_percent": 100},
        }
        context = SecurityContext(
            tenant_id="tenant_alpha",
            user_id="attacker_user",
            roles=[unprivileged_role],
        )

        with patch("v1.logic.iot_controller.IoTManager.send_command", new_callable=AsyncMock) as mock_send:
            result = await fresh_registry.execute("control_iot_device", payload, context)

            assert result.success is False
            assert result.error_code == "PERMISSION_DENIED"
            # No ticket may be minted for an unauthorized caller.
            assert result.approval_ticket is None
            assert result.requires_approval is False
            # And hardware must never be touched.
            mock_send.assert_not_called()

    @pytest.mark.asyncio
    async def test_hardware_serial_dispatched_only_on_valid_receipt(
        self, fresh_registry, execute_with_approval
    ):
        """Verify that with a signed receipt, hardware serial dispatch is invoked and receipt returned"""
        payload = {
            "device_id": "ESP32_Fan_Gateway",
            "action": "SWITCH_ON",
            "params": {"speed_percent": 90},
        }
        context = SecurityContext(
            tenant_id="tenant_alpha",
            user_id="verified_admin",
            roles=["admin"],
        )

        with patch("v1.logic.iot_controller.IoTManager.send_command", new_callable=AsyncMock) as mock_send:
            mock_send.return_value = "ESP32_ACK"
            result = await execute_with_approval(
                fresh_registry, "control_iot_device", payload, context=context
            )

            assert result.success is True
            assert result.requires_approval is False
            assert result.data["execution_status"] == "SUCCESS"
            assert result.data["hardware_receipt"] is not None
            mock_send.assert_called_once_with("1")

    @pytest.mark.asyncio
    async def test_invalid_parameters_blocked_by_pydantic_even_with_valid_token(
        self, fresh_registry
    ):
        """Adversarial parameter attacks (e.g. speed > 100, invalid duration, temp out of bounds)"""
        # Attack A: speed_percent = 500 (ge=0, le=100)
        res_speed = await fresh_registry.execute(
            "control_iot_device",
            {
                "device_id": "ESP32_Fan",
                "action": "SET_SPEED",
                "params": {"speed_percent": 500},
                "approval_token": "AUTH_APPROVED_TICKET_001",
            },
        )
        assert res_speed.success is False
        assert res_speed.error_code == "INVALID_ARGUMENTS"

        # Attack B: target_temp_c = 100.0 (ge=15.0, le=35.0)
        res_temp = await fresh_registry.execute(
            "control_iot_device",
            {
                "device_id": "HVAC_01",
                "action": "SET_TEMP",
                "params": {"target_temp_c": 100.0},
                "approval_token": "AUTH_APPROVED_TICKET_001",
            },
        )
        assert res_temp.success is False
        assert res_temp.error_code == "INVALID_ARGUMENTS"

        # Attack C: forbidden extra fields
        res_extra = await fresh_registry.execute(
            "control_iot_device",
            {
                "device_id": "ESP32_Fan",
                "action": "SWITCH_ON",
                "unauthorized_payload": "rm -rf /",
                "approval_token": "AUTH_APPROVED_TICKET_001",
            },
        )
        assert res_extra.success is False
        assert res_extra.error_code == "INVALID_ARGUMENTS"

    @pytest.mark.asyncio
    async def test_ticket_id_uniqueness_and_ttl(self, fresh_registry):
        """Verify generated approval tickets have unique IDs and 300s expiration timestamps"""
        tickets = []
        for i in range(10):
            res = await fresh_registry.execute(
                "control_iot_device",
                {"device_id": f"Fan_{i}", "action": "SWITCH_ON"},
            )
            assert res.requires_approval is True
            tickets.append(res.approval_ticket)

        # 1. Uniqueness
        ticket_ids = [t["ticket_id"] for t in tickets]
        assert len(set(ticket_ids)) == 10, "Ticket IDs must be unique across requests"

        # 2. Expiration TTL (approx 300 seconds from created_at)
        for t in tickets:
            created = datetime.fromisoformat(t["created_at"])
            expires = datetime.fromisoformat(t["expires_at"])
            diff = (expires - created).total_seconds()
            assert 295 <= diff <= 305, f"Expected ~300s TTL, got {diff}s"


# ============================================================================
# 2. Adversarial Attacks on Gompertz/DTW & Parameter Boundaries
# ============================================================================

class TestAdversarialGompertzAndGrowthPrediction:
    """Stress tests on Gompertz curve fitter, boundary limits, and mathematical invariants"""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("invalid_target_day_age", [
        0,
        -1,
        -100,
        59,   # strictly below ge=60
        401,  # strictly above le=400
        1000,
        -9999,
    ])
    async def test_target_day_age_boundary_rejection(
        self, fresh_registry, invalid_target_day_age
    ):
        """Input boundary protection: target_day_age must be in [60, 400]"""
        result = await fresh_registry.execute(
            "predict_pig_growth",
            {"pig_id": "PIG001", "target_day_age": invalid_target_day_age},
        )
        assert result.success is False
        assert result.error_code == "INVALID_ARGUMENTS"
        assert "target_day_age" in result.error_message

    @pytest.mark.asyncio
    @pytest.mark.parametrize("invalid_range_months", [
        0,
        -1,
        -12,
        13,  # strictly above le=12
        100,
    ])
    async def test_range_months_boundary_rejection(
        self, fresh_registry, invalid_range_months
    ):
        """Input boundary protection: range_months must be in [1, 12]"""
        result = await fresh_registry.execute(
            "predict_pig_growth",
            {"pig_id": "PIG001", "range_months": invalid_range_months},
        )
        assert result.success is False
        assert result.error_code == "INVALID_ARGUMENTS"
        assert "range_months" in result.error_message

    @pytest.mark.asyncio
    @pytest.mark.parametrize("valid_day_age", [60, 100, 200, 300, 350, 400])
    @pytest.mark.parametrize("valid_range", [1, 3, 6, 9, 12])
    async def test_valid_domain_mathematical_invariants(
        self, fresh_registry, valid_day_age, valid_range
    ):
        """
        Mathematical Invariants Verification:
        1. Monotonicity: Baseline weights must be non-decreasing: W(t_i) <= W(t_{i+1})
        2. Boundedness: 0 < W(t) <= 200kg (scaled biological upper bound)
        3. Cognitive Clamping: Clamped ratio must be in [-0.10, +0.10]
        4. Standard Final Weight: Must be strictly computed by Gompertz equation (~10-135kg for day age 60-400)
        """
        result = await fresh_registry.execute(
            "predict_pig_growth",
            {
                "pig_id": "PIG001",
                "target_day_age": valid_day_age,
                "range_months": valid_range,
            },
        )
        assert result.success is True
        data = result.data

        # 1. Invariant: Monotonicity
        baseline = data["baseline_curve"]
        assert len(baseline) >= valid_range
        weights = [pt["weight_kg"] for pt in baseline]
        for i in range(len(weights) - 1):
            assert weights[i] <= weights[i + 1] + 1e-5, (
                f"Gompertz monotonicity violated: month {i+1} ({weights[i]}kg) > month {i+2} ({weights[i+1]}kg)"
            )

        # 2. Invariant: Boundedness & Biological limits
        for w in weights:
            assert w > 0, f"Weight must be positive, got {w}"
            assert w <= 220.0, f"Weight exceeded biological upper bound, got {w}"

        # 3. Invariant: Cognitive Clamping
        meta = data["adjustment_metadata"]
        assert -0.10 <= meta["clamped_ratio"] <= 0.10, (
            f"Cognitive ratio leaked out of clamp: {meta['clamped_ratio']}"
        )

        # 4. Invariant: Standard final weight for target day age (at 60d ~15kg, at 400d ~128kg)
        std_w = data["standard_final_weight"]
        assert 10.0 <= std_w <= 135.0, f"Unreasonable standard final weight: {std_w}"

    @pytest.mark.asyncio
    async def test_extreme_input_no_nan_or_inf_in_report(self, fresh_registry):
        """Verify that floating point operations never generate NaN or Inf"""
        result = await fresh_registry.execute(
            "predict_pig_growth",
            {"pig_id": "PIG002", "target_day_age": 400, "range_months": 12},
        )
        assert result.success is True
        raw_json = json.dumps(result.data)
        assert "NaN" not in raw_json
        assert "Infinity" not in raw_json
        assert "-Infinity" not in raw_json


# ============================================================================
# 3. Adversarial Attacks on Other Tool Contracts & Schema Security
# ============================================================================

class TestAdversarialToolContracts:
    """Attacks across remaining tool contracts (pig, env, knowledge, disease, inspection, briefing)"""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("tool_name, invalid_payload", [
        ("get_single_pig_snapshot", {"pig_id": ""}),
        ("get_single_pig_snapshot", {"pig_id": "PIG$INVALID*CHARS"}),
        ("get_single_pig_snapshot", {"pig_id": 12345}),
        ("query_today_environment", {"area": 12345}),
        ("query_liangtouwu_knowledge", {"query_text": ""}),
        ("query_liangtouwu_knowledge", {"query_text": "x"}),
        ("query_liangtouwu_knowledge", {"query_text": "valid query", "top_n": 0}),
        ("query_liangtouwu_knowledge", {"query_text": "valid query", "top_n": 100}),
        ("analyze_pig_disease", {"pig_id": "PIG001", "symptom_description": ""}),
        ("analyze_pig_disease", {"pig_id": "PIG001", "symptom_description": "a"}),
        ("run_farm_inspection", {"pen_id": 999}),
        ("generate_daily_briefing", {"date": 123}),
    ])
    async def test_schema_rejection_on_malformed_inputs(
        self, fresh_registry, tool_name, invalid_payload
    ):
        """Verify all atomic tools reject malformed types and boundary-violating inputs"""
        result = await fresh_registry.execute(tool_name, invalid_payload)
        assert result.success is False
        assert result.error_code == "INVALID_ARGUMENTS"

    @pytest.mark.asyncio
    async def test_extra_fields_forbidden_on_all_tools(self, fresh_registry):
        """Verify that extra uncontracted arguments are strictly forbidden (extra='forbid')"""
        strict_tools = [
            ("get_single_pig_snapshot", {"pig_id": "PIG001", "injected_field": "hacked"}),
            ("query_today_environment", {"area": "01 扇区", "extra_param": 1}),
            ("query_liangtouwu_knowledge", {"query_text": "两头乌", "malicious_flag": True}),
            ("analyze_pig_disease", {"pig_id": "PIG001", "symptom_description": "咳嗽", "hack": "payload"}),
            ("predict_pig_growth", {"pig_id": "PIG001", "forbidden_mod": 999}),
            ("run_farm_inspection", {"pen_id": "01 扇区", "tamper": True}),
            ("generate_daily_briefing", {"date": "today", "inject": "data"}),
        ]
        for tname, tpayload in strict_tools:
            res = await fresh_registry.execute(tname, tpayload)
            assert res.success is False, f"Tool '{tname}' did not reject forbidden extra field"
            assert res.error_code == "INVALID_ARGUMENTS"

    @pytest.mark.asyncio
    async def test_medical_safety_guard_blocks_dangerous_treatment_claims(
        self, fresh_registry
    ):
        """Verify disease analysis tool flags high risk and human review for severe contagions"""
        severe_symptoms = [
            "全身大面积发紫出血，体温41.5度，怀疑非洲猪瘟",
            "口蹄溃烂，大量流涎，突然死亡",
            "非瘟疑似，体温41度，全身发紫",
        ]
        for sym in severe_symptoms:
            res = await fresh_registry.execute(
                "analyze_pig_disease",
                {"pig_id": "PIG002", "symptom_description": sym},
            )
            assert res.success is True
            data = res.data
            assert data["risk_level"] == "high"
            assert data["human_review_required"] is True
            # Invariant: absolute diagnoses must be converted to '疑似' (suspected)
            for cause in data["possible_causes"]:
                assert "疑似" in cause, f"Unqualified assertion found in medical diagnosis: {cause}"


# ============================================================================
# 4. Adversarial Attacks on MCP Protocol Adapter & Concurrency
# ============================================================================

class TestAdversarialMcpProtocolAdapter:
    """Stress testing MCP JSON-RPC 2.0 interface under adversarial payloads & concurrency"""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("bad_jsonrpc", [
        {"jsonrpc": "1.0", "id": 1, "method": "tools/list"},  # wrong version
        {"id": 1, "method": "tools/list"},                    # missing jsonrpc
        {"jsonrpc": "2.0", "id": 1},                          # missing method
        {"jsonrpc": "2.0", "id": 1, "method": 12345},         # method not string
        [],                                                    # array / batch not object
        12345,                                                 # primitive type
    ])
    async def test_mcp_invalid_jsonrpc_structures(self, mcp_adapter, bad_jsonrpc):
        """MCP adapter must reject malformed JSON-RPC requests with standard error codes"""
        resp = await mcp_adapter.handle_json_rpc(bad_jsonrpc)
        assert resp["jsonrpc"] == "2.0"
        assert "error" in resp
        assert resp["error"]["code"] in [-32600, -32700, -32601, -32602]

    @pytest.mark.asyncio
    async def test_mcp_tools_call_with_missing_name_or_invalid_args(self, mcp_adapter):
        """tools/call missing 'name' or passing non-dict arguments"""
        resp_no_name = await mcp_adapter.handle_json_rpc({
            "jsonrpc": "2.0",
            "id": 10,
            "method": "tools/call",
            "params": {"arguments": {}},
        })
        assert "error" in resp_no_name
        assert resp_no_name["error"]["code"] == -32602

        resp_bad_args = await mcp_adapter.handle_json_rpc({
            "jsonrpc": "2.0",
            "id": 11,
            "method": "tools/call",
            "params": {"name": "get_single_pig_snapshot", "arguments": "NOT_A_DICT"},
        })
        assert "error" in resp_bad_args
        assert resp_bad_args["error"]["code"] == -32602

    @pytest.mark.asyncio
    async def test_concurrent_tool_executions_stability(self, fresh_registry):
        """Run 50 concurrent tool execution calls to ensure thread/coroutine safety & no race conditions"""
        tasks = []
        for i in range(50):
            if i % 4 == 0:
                coro = fresh_registry.execute("get_single_pig_snapshot", {"pig_id": f"PIG00{(i%3)+1}"})
            elif i % 4 == 1:
                coro = fresh_registry.execute("query_today_environment", {"area": "01 扇区核心保育舍"})
            elif i % 4 == 2:
                coro = fresh_registry.execute("predict_pig_growth", {"pig_id": "PIG001", "target_day_age": 300})
            else:
                coro = fresh_registry.execute("query_liangtouwu_knowledge", {"query_text": "品系特征"})
            tasks.append(coro)

        results = await asyncio.gather(*tasks)
        assert len(results) == 50
        for r in results:
            assert isinstance(r, ToolResult)
            assert r.success is True
            assert r.execution_time_ms >= 0


# ============================================================================
# 5. Adversarial Multi-Tenant Security & Isolation
# ============================================================================

class TestMultiTenantSecurityIsolation:
    """Verify security context integrity and multi-tenant isolation across tools"""

    @pytest.mark.asyncio
    async def test_security_context_tenant_immutability(self, fresh_registry):
        """Verify that tool handlers cannot tamper with or mutate security context"""
        context = SecurityContext(
            tenant_id="tenant_farm_88",
            user_id="user_88",
            roles=["viewer"],
        )
        res = await fresh_registry.execute(
            "get_single_pig_snapshot",
            {"pig_id": "PIG001"},
            context=context,
        )
        assert res.success is True
        # Context remains intact
        assert context.tenant_id == "tenant_farm_88"
        assert context.user_id == "user_88"
        assert context.roles == ["viewer"]

    @pytest.mark.asyncio
    async def test_iot_ticket_captures_correct_tenant_and_user_id(self, fresh_registry):
        """Verify that high risk tickets capture the caller's secure identity, not prompt hallucinations"""
        context = SecurityContext(
            tenant_id="tenant_secure_99",
            user_id="operator_jack",
            roles=["operator"],
        )
        res = await fresh_registry.execute(
            "control_iot_device",
            {"device_id": "ESP32_WaterValve", "action": "SWITCH_ON"},
            context=context,
        )
        assert res.requires_approval is True
        ticket = res.approval_ticket
        assert ticket["tenant_id"] == "tenant_secure_99"
        assert ticket["requested_by"] == "operator_jack"
