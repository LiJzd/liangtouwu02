# -*- coding: utf-8 -*-
"""
PigBot DSH - Milestone 2 (M2) Adversarial Stress & Challenge Test Harness
========================================================================
Empirical verification harness targeting:
1. Malformed / Hostile JSON-RPC 2.0 Payloads & MCP Adapter Edge Cases
2. Circuit Breaker Boundary Conditions, State Machine & High Concurrency
3. Timeout Enforcement, Async Cancellation & Retry Backoff Resilience
4. L3 IoT Approval Hard Gate Security & Boundary Bypass Attempts
5. Dual-Track Mathematical Invariants, Extreme Values & Type Confusion
"""

import asyncio
import json
import os
import sys
import time
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest

# Ensure root paths are in sys.path
_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_DSH_DIR = os.path.abspath(os.path.join(_CURRENT_DIR, ".."))
_AI_SERVICE_DIR = os.path.abspath(os.path.join(_CURRENT_DIR, "../.."))
_PIG_RAG_DIR = os.path.join(_AI_SERVICE_DIR, "pig_rag")

for p in [_AI_SERVICE_DIR, _DSH_DIR, _PIG_RAG_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

from tools.contracts import (
    RiskLevel,
    SecurityContext,
    ToolContract,
    ToolResult,
    convert_pydantic_to_draft07,
)
from tools.registry import ToolRegistry, CircuitBreaker
from tools.mcp_adapter import McpProtocolAdapter
from tools import register_all_default_tools


@pytest.fixture
def clean_registry(admin_principal):
    """
    Registry acting as ADMIN so every risk tier is reachable. Tests probing
    authorization pass their own lower-privilege SecurityContext to execute().
    """
    registry = ToolRegistry(default_security_context=admin_principal)
    register_all_default_tools(registry)
    return registry


@pytest.fixture
def mcp(clean_registry):
    return McpProtocolAdapter(registry=clean_registry)


# ============================================================================
# 1. Hostile & Invalid JSON-RPC 2.0 Payload Probing
# ============================================================================

class TestJsonRpcAdversarialProbing:
    """Probe JSON-RPC 2.0 protocol implementation with hostile/malformed payloads"""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("malformed_json", [
        "",
        "{",
        '{"jsonrpc": "2.0", "method": "tools/list"',  # Truncated
        '{"jsonrpc": "2.0", "method": "tools/list",}',  # Trailing comma
        "null",
        "12345",
        '"pure_string"',
        "true",
    ])
    async def test_malformed_json_strings_return_parse_or_invalid_request_error(self, mcp, malformed_json):
        resp = await mcp.handle_json_rpc(malformed_json)
        assert resp["jsonrpc"] == "2.0"
        assert "error" in resp
        # Must be either -32700 (Parse error) or -32600 (Invalid Request)
        assert resp["error"]["code"] in [-32700, -32600]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("invalid_request", [
        {},  # Missing jsonrpc & method
        {"jsonrpc": "1.0", "method": "tools/list", "id": 1},  # Unsupported version
        {"jsonrpc": 2.0, "method": "tools/list", "id": 2},  # Numeric version instead of string
        {"jsonrpc": "2.0", "id": 3},  # Missing method
        {"jsonrpc": "2.0", "method": "", "id": 4},  # Empty method
        {"jsonrpc": "2.0", "method": None, "id": 5},  # Null method
    ])
    async def test_invalid_jsonrpc_structure_returns_invalid_request(self, mcp, invalid_request):
        resp = await mcp.handle_json_rpc(invalid_request)
        assert resp["jsonrpc"] == "2.0"
        assert "error" in resp
        assert resp["error"]["code"] == -32600

    @pytest.mark.asyncio
    @pytest.mark.parametrize("weird_method", [
        "__init__",
        "__dict__",
        "eval",
        "system",
        "tools/unknown_action_xyz",
        "../../../etc/passwd",
        "DROP TABLE tools;",
        "tools/list/extra/path",
    ])
    async def test_unsupported_methods_return_method_not_found(self, mcp, weird_method):
        req = {"jsonrpc": "2.0", "id": "probe-method", "method": weird_method, "params": {}}
        resp = await mcp.handle_json_rpc(req)
        assert resp["jsonrpc"] == "2.0"
        assert resp["id"] == "probe-method"
        assert "error" in resp
        assert resp["error"]["code"] == -32601

    @pytest.mark.asyncio
    @pytest.mark.parametrize("invalid_call_params", [
        None,
        "not_a_dict",
        12345,
        [],
        {},  # Missing 'name'
        {"name": ""},
        {"name": "get_single_pig_snapshot", "arguments": "not_a_dict"},
        {"name": "get_single_pig_snapshot", "arguments": [1, 2, 3]},
        {"name": "get_single_pig_snapshot", "arguments": 123},
    ])
    async def test_malformed_tools_call_params_returns_invalid_params_error(self, mcp, invalid_call_params):
        req = {
            "jsonrpc": "2.0",
            "id": 888,
            "method": "tools/call",
            "params": invalid_call_params,
        }
        resp = await mcp.handle_json_rpc(req)
        assert resp["jsonrpc"] == "2.0"
        assert resp["id"] == 888
        assert "error" in resp
        assert resp["error"]["code"] == -32602

    @pytest.mark.asyncio
    @pytest.mark.parametrize("req_id", [
        None,
        0,
        -1,
        "uuid-v4-abc-123",
        1000000000000000,
        "特殊字符-🆔",
    ])
    async def test_jsonrpc_id_preservation_across_calls(self, mcp, req_id):
        req = {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": "ping",
            "params": {},
        }
        resp = await mcp.handle_json_rpc(req)
        assert resp["jsonrpc"] == "2.0"
        assert resp["id"] == req_id
        assert resp["result"] == {}


# ============================================================================
# 2. Circuit Breaker Adversarial Probing & Stress
# ============================================================================

class TestCircuitBreakerAdversarial:
    """Stress test circuit breaker state transitions, isolation, and fast-fail behavior"""

    @pytest.mark.asyncio
    async def test_circuit_breaker_isolation_between_tools(self, clean_registry):
        # Register a broken tool
        @clean_registry.tool(name="tool_failing", description="Failing", timeout_seconds=1.0)
        async def failing_handler(args):
            raise ConnectionRefusedError("Dead service")

        # Trip tool_failing breaker (5 consecutive failures)
        for _ in range(5):
            res = await clean_registry.execute("tool_failing", {})
            assert res.success is False

        # Verify tool_failing is OPEN
        trip_res = await clean_registry.execute("tool_failing", {})
        assert trip_res.error_code == "CIRCUIT_OPEN"

        # Verify other tools (e.g. get_single_pig_snapshot) remain unaffected and CLOSED
        good_res = await clean_registry.execute("get_single_pig_snapshot", {"pig_id": "PIG001"})
        assert good_res.success is True
        assert good_res.data["pig_id"] == "PIG001"

    @pytest.mark.asyncio
    async def test_circuit_breaker_consecutive_success_resets_counter(self, admin_principal):
        registry = ToolRegistry(default_security_context=admin_principal)
        should_fail = True

        @registry.tool(name="toggle_tool", description="Toggle", timeout_seconds=1.0)
        async def toggle_handler(args):
            if should_fail:
                raise ValueError("Planned error")
            return {"status": "ok"}

        cb = registry._circuit_breakers["toggle_tool"]
        cb.failure_threshold = 4

        # 3 failures (below threshold of 4)
        for _ in range(3):
            await registry.execute("toggle_tool", {})
        assert cb.failure_count == 3
        assert cb.is_open is False

        # 1 success resets failure_count to 0
        should_fail = False
        res = await registry.execute("toggle_tool", {})
        assert res.success is True
        assert cb.failure_count == 0
        assert cb.is_open is False

        # Next 3 failures still won't trip breaker (needs 4 consecutive)
        should_fail = True
        for _ in range(3):
            await registry.execute("toggle_tool", {})
        assert cb.failure_count == 3
        assert cb.is_open is False

        # 4th consecutive failure trips it
        await registry.execute("toggle_tool", {})
        assert cb.failure_count == 4
        assert cb.is_open is True

    @pytest.mark.asyncio
    async def test_concurrent_fast_fail_when_circuit_open(self, admin_principal):
        registry = ToolRegistry(default_security_context=admin_principal)

        @registry.tool(name="heavy_broken_tool", description="Broken", timeout_seconds=2.0)
        async def heavy_broken_handler(args):
            await asyncio.sleep(0.05)
            raise RuntimeError("Out of memory")

        cb = registry._circuit_breakers["heavy_broken_tool"]
        cb.failure_threshold = 3
        cb.reset_timeout = 10.0

        # Trip breaker with 3 sequential failures
        for _ in range(3):
            await registry.execute("heavy_broken_tool", {})
        assert cb.is_open is True

        # Launch 50 concurrent executions
        start = time.perf_counter()
        tasks = [registry.execute("heavy_broken_tool", {}) for _ in range(50)]
        results = await asyncio.gather(*tasks)
        elapsed = time.perf_counter() - start

        # All 50 must immediately fail with CIRCUIT_OPEN in under 0.1s total
        for res in results:
            assert res.success is False
            assert res.error_code == "CIRCUIT_OPEN"
        assert elapsed < 0.2, f"Concurrent fast fail took too long: {elapsed}s"


# ============================================================================
# 3. Timeout Enforcement & Async Cancellation Stress
# ============================================================================

class TestTimeoutAndCancellationStress:
    """Verify strict timeout bounds and async task termination"""

    @pytest.mark.asyncio
    async def test_hanging_infinite_loop_cancelled_strictly(self, admin_principal):
        registry = ToolRegistry(default_security_context=admin_principal)
        cancelled = False

        @registry.tool(name="hanging_tool", description="Infinite sleep", timeout_seconds=0.15)
        async def hanging_handler(args):
            nonlocal cancelled
            try:
                while True:
                    await asyncio.sleep(0.05)
            except asyncio.CancelledError:
                cancelled = True
                raise

        start = time.perf_counter()
        res = await registry.execute("hanging_tool", {})
        elapsed = time.perf_counter() - start

        assert res.success is False
        assert res.error_code == "TIMEOUT_ERROR"
        assert "timed out after 0.15s" in res.error_message
        assert elapsed < 0.35
        # The coroutine must have received CancelledError
        assert cancelled is True

    @pytest.mark.asyncio
    async def test_sub_millisecond_timeout(self, admin_principal):
        registry = ToolRegistry(default_security_context=admin_principal)

        @registry.tool(name="micro_timeout_tool", description="Micro", timeout_seconds=0.001)
        async def micro_handler(args):
            await asyncio.sleep(0.05)
            return {"ok": True}

        res = await registry.execute("micro_timeout_tool", {})
        assert res.success is False
        assert res.error_code == "TIMEOUT_ERROR"

    @pytest.mark.asyncio
    async def test_timeout_with_exponential_retries(self, admin_principal):
        registry = ToolRegistry(default_security_context=admin_principal)
        call_count = 0

        @registry.tool(
            name="retrying_timeout_tool",
            description="Times out on all retries",
            timeout_seconds=0.1,
            max_retries=2,
            retry_backoff_base=0.05,
        )
        async def retrying_timeout_handler(args):
            nonlocal call_count
            call_count += 1
            await asyncio.sleep(0.5)
            return {"ok": True}

        start = time.perf_counter()
        res = await registry.execute("retrying_timeout_tool", {})
        elapsed = time.perf_counter() - start

        assert res.success is False
        assert res.error_code == "TIMEOUT_ERROR"
        assert call_count == 3  # Initial + 2 retries
        # Min duration = 3 * 0.1s + 0.05s + 0.10s = 0.45s
        assert elapsed >= 0.40
        assert elapsed < 1.0


# ============================================================================
# 4. L3 IoT Approval Hard Gate Security & Bypass Probing
# ============================================================================

class TestIotApprovalGateSecurityAdversarial:
    """Attempt various token bypass and malformed input attacks against L3 IoT Gate"""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("fake_token", [
        "",
        " ",
        "NONE",
        "true",
        "admin",
        "AUTH_APPROVED",  # Missing trailing identifier
        "AUTH_APPROVED_",  # Incomplete
        "TICKET_APPROVAL",
        "INVALID_TOKEN_PREFIX_123",
        "AUTH_APPROVED_DROP_TABLE",
        "../../../etc/shadow",
        "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
    ])
    async def test_fake_approval_tokens_fail_and_suspend(self, clean_registry, fake_token):
        res = await clean_registry.execute(
            "control_iot_device",
            {
                "device_id": "ESP32_Fan_Gateway",
                "action": "SWITCH_ON",
                "approval_token": fake_token,
            },
        )
        # Invalid/fake tokens must NOT execute; must suspend with requires_approval=True
        assert res.success is False
        assert res.requires_approval is True
        assert res.error_code == "APPROVAL_REQUIRED"
        assert res.approval_ticket is not None
        assert res.approval_ticket["risk_level"] == "L3"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("legacy_token", [
        "AUTH_APPROVED_TICKET_001",
        "AUTH_APPROVED_ADMIN_SEC_2026",
        "TICKET_APPROVAL_9999",
        "MOCK_VALID_APPROVAL_TOKEN_ADMIN",
        "AUTH_APPROVED_0123456789abcdef0123456789abcdef",
    ])
    async def test_legacy_shape_matched_tokens_no_longer_authorize(
        self, clean_registry, legacy_token
    ):
        """
        These strings used to actuate hardware.

        The gate accepted any token matching a naming convention, so a caller who
        knew the shape — or read it in this repository — could switch on a fan.
        Approval is now an HMAC receipt over a specific ticket, so a well-shaped
        but unsigned string must suspend for real human approval instead.
        """
        res = await clean_registry.execute(
            "control_iot_device",
            {
                "device_id": "ESP32_Fan_Gateway",
                "action": "SWITCH_ON",
                "approval_token": legacy_token,
            },
        )
        assert res.success is False
        assert res.requires_approval is True
        assert res.error_code == "APPROVAL_REQUIRED"

    @pytest.mark.asyncio
    async def test_signed_receipt_executes_successfully(
        self, clean_registry, execute_with_approval, admin_principal
    ):
        """The positive path: a real signed receipt does actuate the device."""
        with patch(
            "v1.logic.iot_controller.IoTManager.send_command", new_callable=AsyncMock
        ) as mock_send:
            mock_send.return_value = True
            res = await execute_with_approval(
                clean_registry,
                "control_iot_device",
                {"device_id": "ESP32_Fan_Gateway", "action": "SWITCH_ON"},
                context=admin_principal,
            )

        assert res.success is True
        assert res.requires_approval is False
        assert res.data["execution_status"] == "SUCCESS"
        assert res.data["simulated"] is False
        assert res.data["dispatched_command"] == "1"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("invalid_params", [
        {"speed_percent": -5},  # min 0
        {"speed_percent": 105},  # max 100
        {"target_temp_c": 10.0},  # min 15.0
        {"target_temp_c": 40.0},  # max 35.0
        {"feed_weight_kg": 0.1},  # min 0.5
        {"feed_weight_kg": 20.0},  # max 10.0
        {"duration_seconds": 0},  # min 1
        {"duration_seconds": 10000},  # max 3600
    ])
    async def test_iot_parameter_boundary_enforcement(self, clean_registry, invalid_params):
        # Even with valid token, out-of-boundary parameters must be rejected
        res = await clean_registry.execute(
            "control_iot_device",
            {
                "device_id": "ESP32_Fan_Gateway",
                "action": "SET_SPEED",
                "params": invalid_params,
                "approval_token": "AUTH_APPROVED_VALID_123",
            },
        )
        assert res.success is False
        assert res.error_code == "INVALID_ARGUMENTS"

    @pytest.mark.asyncio
    async def test_forbidden_extra_fields_in_iot_input(self, clean_registry):
        res = await clean_registry.execute(
            "control_iot_device",
            {
                "device_id": "ESP32_Fan_Gateway",
                "action": "SWITCH_ON",
                "approval_token": "AUTH_APPROVED_VALID_123",
                "malicious_injected_field": "sudo_override",
            },
        )
        assert res.success is False
        assert res.error_code == "INVALID_ARGUMENTS"
        assert "extra_forbidden" in res.error_message or "malicious_injected_field" in res.error_message


# ============================================================================
# 5. Dual-Track Mathematical Invariants & Extreme Boundaries
# ============================================================================

class TestMathematicalInvariantsAndBoundaries:
    """Stress-test Gompertz equation and DTW curve clamping against extreme inputs"""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("pig_id", ["PIG001", "PIG002", "PIG007", "RANDOM_VALID_PIG_99"])
    async def test_gompertz_monotonic_growth_invariants(self, clean_registry, pig_id):
        res = await clean_registry.execute(
            "predict_pig_growth",
            {"pig_id": pig_id, "target_day_age": 300, "range_months": 6},
        )
        assert res.success is True
        baseline = res.data["baseline_curve"]
        adjusted = res.data["adjusted_curve"]

        # 1. Weights must be strictly positive and non-decreasing
        for i in range(len(baseline) - 1):
            assert baseline[i]["weight_kg"] <= baseline[i + 1]["weight_kg"]
            assert adjusted[i]["weight_kg"] <= adjusted[i + 1]["weight_kg"]

        # 2. Clamped ratio must never exceed [-0.10, +0.10]
        meta = res.data["adjustment_metadata"]
        assert -0.10 <= meta["clamped_ratio"] <= 0.10

        # 3. Final weight must be physically bounded for Liangtouwu (40kg to 160kg)
        pred_final = res.data["predicted_final_weight"]
        assert 40.0 <= pred_final <= 160.0

    @pytest.mark.asyncio
    @pytest.mark.parametrize("target_day_age", [59, 401, -100, 0, 9999])
    async def test_predict_growth_invalid_day_age_rejection(self, clean_registry, target_day_age):
        res = await clean_registry.execute(
            "predict_pig_growth",
            {"pig_id": "PIG001", "target_day_age": target_day_age},
        )
        assert res.success is False
        assert res.error_code == "INVALID_ARGUMENTS"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("range_months", [0, 13, -1, 100])
    async def test_predict_growth_invalid_range_months_rejection(self, clean_registry, range_months):
        res = await clean_registry.execute(
            "predict_pig_growth",
            {"pig_id": "PIG001", "range_months": range_months},
        )
        assert res.success is False
        assert res.error_code == "INVALID_ARGUMENTS"


# ============================================================================
# 6. Domain Tool Input Schema Boundary & Injection Probing
# ============================================================================

class TestDomainToolsInjectionAndBoundaryProbing:
    """Probe individual domain tools with injection patterns, empty inputs, and boundary values"""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("hostile_pig_id", [
        "PIG' OR 1=1 --",
        "PIG<script>alert(1)</script>",
        "PIG/../secret",
        "PIG\x00NULL",
        "PIG 001",  # Contains whitespace
        "pig!id",
        "",
    ])
    async def test_get_single_pig_snapshot_hostile_id_rejected(self, clean_registry, hostile_pig_id):
        res = await clean_registry.execute("get_single_pig_snapshot", {"pig_id": hostile_pig_id})
        assert res.success is False
        assert res.error_code == "INVALID_ARGUMENTS"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("valid_pig_id", [
        "PIG001",
        "pig002",
        "LTW-003",
        "PIG_999",
        "JIN-HUA-PIG-42",
    ])
    async def test_get_single_pig_snapshot_valid_patterns_accepted(self, clean_registry, valid_pig_id):
        res = await clean_registry.execute("get_single_pig_snapshot", {"pig_id": valid_pig_id})
        assert res.success is True
        assert res.data["pig_id"].upper() == valid_pig_id.upper()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("query_text", [
        "a",  # min_length 2 violated
        "",
    ])
    async def test_query_liangtouwu_knowledge_min_length_enforced(self, clean_registry, query_text):
        res = await clean_registry.execute("query_liangtouwu_knowledge", {"query_text": query_text})
        assert res.success is False
        assert res.error_code == "INVALID_ARGUMENTS"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("top_n", [0, 11, -1, 100])
    async def test_query_liangtouwu_knowledge_top_n_bounds_enforced(self, clean_registry, top_n):
        res = await clean_registry.execute(
            "query_liangtouwu_knowledge",
            {"query_text": "金华两头乌标准", "top_n": top_n},
        )
        assert res.success is False
        assert res.error_code == "INVALID_ARGUMENTS"

    @pytest.mark.asyncio
    async def test_analyze_pig_disease_empty_symptom_rejected(self, clean_registry):
        res = await clean_registry.execute(
            "analyze_pig_disease",
            {"pig_id": "PIG001", "symptom_description": ""},
        )
        assert res.success is False
        assert res.error_code == "INVALID_ARGUMENTS"

    @pytest.mark.asyncio
    async def test_security_context_tenant_isolation_in_trace(self, clean_registry):
        ctx = SecurityContext(
            tenant_id="custom_tenant_alpha",
            user_id="researcher_99",
            roles=["veterinarian"],
            request_id="req-trace-001",
        )
        res = await clean_registry.execute(
            "analyze_pig_disease",
            {"pig_id": "PIG002", "symptom_description": "轻度咳嗽"},
            context=ctx,
        )
        assert res.success is True
        assert res.trace_events is not None
        assert len(res.trace_events) >= 2
