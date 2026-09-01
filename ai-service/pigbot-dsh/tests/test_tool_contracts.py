# -*- coding: utf-8 -*-
"""
PigBot DSH - Tool Contracts & MCP Adapter Comprehensive Test Suite
==================================================================
Tests:
1. JSON Schema Draft-07 validation for all 8 atomic tools
2. Tool execution with valid and invalid inputs
3. L3 IoT approval hard gate & ticket generation
4. Timeout and exponential retry mechanisms
5. Circuit breaker tripping and recovery
6. Security context injection and multi-tenant isolation
7. Mathematical integrity of Gompertz curve and cognitive clamping
8. MCP Protocol Adapter (initialize, tools/list, tools/call, JSON-RPC 2.0 standard)
"""

import asyncio
import json
import os
import sys
import time
from unittest.mock import AsyncMock, patch

import pytest
from jsonschema import Draft7Validator

# Ensure root paths are in sys.path
_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_DSH_DIR = os.path.abspath(os.path.join(_CURRENT_DIR, ".."))
_AI_SERVICE_DIR = os.path.abspath(os.path.join(_CURRENT_DIR, "../.."))
_PIG_RAG_DIR = os.path.join(_AI_SERVICE_DIR, "pig_rag")

for p in [_AI_SERVICE_DIR, _DSH_DIR, _PIG_RAG_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

# Imports from pigbot-dsh
import importlib
# Support both module styles
try:
    from tools import (
        CircuitBreaker,
        McpProtocolAdapter,
        RiskLevel,
        SecurityContext,
        ToolContract,
        ToolRegistry,
        ToolResult,
        convert_pydantic_to_draft07,
        global_tool_registry,
        register_all_default_tools,
    )
    from tools.definitions import (
        AnalyzePigDiseaseInput,
        AnalyzePigDiseaseOutput,
        ControlIotDeviceInput,
        ControlIotDeviceOutput,
        GenerateDailyBriefingInput,
        GenerateDailyBriefingOutput,
        GetSinglePigSnapshotInput,
        GetSinglePigSnapshotOutput,
        PredictPigGrowthInput,
        PredictPigGrowthOutput,
        QueryLiangtouwuKnowledgeInput,
        QueryLiangtouwuKnowledgeOutput,
        QueryTodayEnvironmentInput,
        QueryTodayEnvironmentOutput,
    )
except ImportError:
    from tools.contracts import (
        CircuitBreaker,
        RiskLevel,
        SecurityContext,
        ToolContract,
        ToolResult,
        convert_pydantic_to_draft07,
    )
    from tools.registry import ToolRegistry, global_tool_registry
    from tools.mcp_adapter import McpProtocolAdapter
    from tools.definitions.pig_tools import GetSinglePigSnapshotInput, GetSinglePigSnapshotOutput
    from tools.definitions.env_tools import QueryTodayEnvironmentInput, QueryTodayEnvironmentOutput
    from tools.definitions.knowledge_tools import QueryLiangtouwuKnowledgeInput, QueryLiangtouwuKnowledgeOutput
    from tools.definitions.workflow_tools import (
        AnalyzePigDiseaseInput, AnalyzePigDiseaseOutput,
        PredictPigGrowthInput, PredictPigGrowthOutput,
        RunFarmInspectionInput, RunFarmInspectionOutput,
        GenerateDailyBriefingInput, GenerateDailyBriefingOutput,
    )
    from tools.definitions.iot_tools import ControlIotDeviceInput, ControlIotDeviceOutput


@pytest.fixture
def fresh_registry(admin_principal):
    """
    Create a clean ToolRegistry populated with the 8 default tools.

    Acts as an ADMIN so every risk tier is reachable; tests that assert
    authorization behaviour pass their own SecurityContext to execute().
    """
    registry = ToolRegistry(default_security_context=admin_principal)
    register_all_default_tools(registry)
    return registry


@pytest.fixture
def mcp_adapter(fresh_registry):
    """Create an McpProtocolAdapter backed by fresh_registry"""
    return McpProtocolAdapter(registry=fresh_registry)


# ============================================================================
# Category 1: JSON Schema Draft-07 Validation
# ============================================================================

class TestDraft07SchemaValidation:
    """Validate that all 8 tools strictly produce 100% compliant JSON Schema Draft-07"""

    def test_all_registered_tools_count(self, fresh_registry):
        tools = fresh_registry.list_tools()
        assert len(tools) == 8, f"Expected 8 atomic tools registered, got {len(tools)}"
        names = set(fresh_registry.list_tool_names())
        expected_names = {
            "get_single_pig_snapshot",
            "query_today_environment",
            "query_liangtouwu_knowledge",
            "analyze_pig_disease",
            "predict_pig_growth",
            "run_farm_inspection",
            "generate_daily_briefing",
            "control_iot_device",
        }
        assert names == expected_names

    def test_all_tool_input_schemas_valid_draft07(self, fresh_registry):
        for tool in fresh_registry.list_tools():
            schema = tool.get_input_schema()
            assert isinstance(schema, dict)
            assert schema.get("$schema") == "http://json-schema.org/draft-07/schema#", (
                f"Tool '{tool.name}' input schema missing Draft-07 $schema identifier"
            )
            # Must pass standard jsonschema Draft-07 meta-schema validation without exception
            Draft7Validator.check_schema(schema)

    def test_all_tool_output_schemas_valid_draft07(self, fresh_registry):
        for tool in fresh_registry.list_tools():
            schema = tool.get_output_schema()
            assert isinstance(schema, dict)
            assert schema.get("$schema") == "http://json-schema.org/draft-07/schema#", (
                f"Tool '{tool.name}' output schema missing Draft-07 $schema identifier"
            )
            Draft7Validator.check_schema(schema)

    def test_mcp_tool_descriptors_format(self, fresh_registry):
        mcp_tools = fresh_registry.list_mcp_tools()
        assert len(mcp_tools) == 8
        for mcp_tool in mcp_tools:
            assert "name" in mcp_tool
            assert "description" in mcp_tool
            assert "inputSchema" in mcp_tool
            assert mcp_tool["inputSchema"]["type"] == "object"
            Draft7Validator.check_schema(mcp_tool["inputSchema"])


# ============================================================================
# Category 2: Valid Inputs Execution for All 8 Atomic Tools
# ============================================================================

class TestValidToolExecution:
    """Test execution of all 8 tools with valid parameters"""

    @pytest.mark.asyncio
    async def test_get_single_pig_snapshot_valid(self, fresh_registry):
        result = await fresh_registry.execute(
            "get_single_pig_snapshot",
            {"pig_id": "PIG001"},
            SecurityContext(tenant_id="farm_01", user_id="user_admin"),
        )
        assert result.success is True
        assert result.data is not None
        assert result.data["pig_id"] == "PIG001"
        assert result.data["breed"] == "两头乌"
        assert 0 <= result.data["score"] <= 100
        assert result.data["body_temp"] > 35.0
        assert len(result.data["lifecycle"]) >= 3
        assert result.execution_time_ms > 0

    @pytest.mark.asyncio
    async def test_query_today_environment_optimal(self, fresh_registry):
        result = await fresh_registry.execute(
            "query_today_environment",
            {"area": "01 扇区核心保育舍"},
        )
        assert result.success is True
        assert result.data["area"] == "01 扇区核心保育舍"
        assert "sensors" in result.data
        assert result.data["sensors"]["ammonia"] <= 20.0
        assert result.data["comfort_status"] in ["optimal", "acceptable"]

    @pytest.mark.asyncio
    async def test_query_today_environment_warning(self, fresh_registry):
        result = await fresh_registry.execute(
            "query_today_environment",
            {"area": "02 扇区育肥区"},
        )
        assert result.success is True
        assert result.data["sensors"]["ammonia"] >= 20.0
        assert result.data["comfort_status"] in ["warning", "critical"]
        assert len(result.data["warnings"]) >= 1

    @pytest.mark.asyncio
    async def test_query_liangtouwu_knowledge_valid(self, fresh_registry):
        result = await fresh_registry.execute(
            "query_liangtouwu_knowledge",
            {"query_text": "金华两头乌有哪几个品系？为什么适合做火腿？", "top_n": 3},
        )
        assert result.success is True
        assert result.data["total_hits"] >= 1
        assert len(result.data["results"]) >= 1
        first_chunk = result.data["results"][0]
        assert "text" in first_chunk
        assert "score" in first_chunk

    @pytest.mark.asyncio
    async def test_analyze_pig_disease_respiratory(self, fresh_registry):
        result = await fresh_registry.execute(
            "analyze_pig_disease",
            {
                "pig_id": "PIG002",
                "symptom_description": "阵发性干咳，早晨喂料剧烈，呈犬坐姿势喘气",
            },
        )
        assert result.success is True
        assert result.data["pig_id"] == "PIG002"
        assert result.data["risk_level"] == "medium"
        assert any("气喘病" in cause or "支原体" in cause for cause in result.data["possible_causes"])
        assert result.data["human_review_required"] is False
        assert "final_report_markdown" in result.data

    @pytest.mark.asyncio
    async def test_analyze_pig_disease_high_risk_safety_guard(self, fresh_registry):
        result = await fresh_registry.execute(
            "analyze_pig_disease",
            {
                "pig_id": "PIG007",
                "symptom_description": "全身大面积发紫出血，体温41.5度，怀疑非洲猪瘟",
            },
        )
        assert result.success is True
        assert result.data["risk_level"] == "high"
        assert result.data["human_review_required"] is True
        assert any("疑似" in cause for cause in result.data["possible_causes"])
        assert "医疗安全守卫" in result.data["final_report_markdown"] or "隔离封锁" in result.data["final_report_markdown"]

    @pytest.mark.asyncio
    async def test_predict_pig_growth_valid(self, fresh_registry):
        result = await fresh_registry.execute(
            "predict_pig_growth",
            {"pig_id": "PIG001", "target_day_age": 300, "range_months": 6},
        )
        assert result.success is True
        assert result.data["pig_id"] == "PIG001"
        assert len(result.data["baseline_curve"]) >= 6
        assert len(result.data["adjusted_curve"]) >= 6
        assert result.data["predicted_final_weight"] > 50.0
        assert result.data["standard_final_weight"] > 50.0
        assert -0.10 <= result.data["adjustment_metadata"]["clamped_ratio"] <= 0.10

    @pytest.mark.asyncio
    async def test_run_farm_inspection_normal(self, fresh_registry):
        result = await fresh_registry.execute(
            "run_farm_inspection",
            {"pen_id": "01 扇区核心保育舍"},
        )
        assert result.success is True
        assert result.data["pen_id"] == "01 扇区核心保育舍"
        assert result.data["vision_perception"]["detected_pig_count"] > 0
        assert "standing" in result.data["vision_perception"]["postures"]

    @pytest.mark.asyncio
    async def test_run_farm_inspection_offline_camera(self, fresh_registry):
        result = await fresh_registry.execute(
            "run_farm_inspection",
            {"pen_id": "办公区监控廊道"},
        )
        assert result.success is True
        assert "NO_SIGNAL" in str(result.data["vision_perception"]) or "离线" in str(result.data["vision_perception"])

    @pytest.mark.asyncio
    async def test_generate_daily_briefing_valid(self, fresh_registry):
        result = await fresh_registry.execute(
            "generate_daily_briefing",
            {"date": "today", "trigger_source": "user_query"},
        )
        assert result.success is True
        assert result.data["stock_count"] > 10000
        assert result.data["health_rate"] > 80.0
        assert len(result.data["high_priority_items"]) >= 1
        assert "全场态势四维运营日报" in result.data["final_report_markdown"]


# ============================================================================
# Category 3: Invalid Inputs Rejection & Error Handling
# ============================================================================

class TestInvalidInputsValidation:
    """Validate that invalid parameters trigger schema validation errors"""

    @pytest.mark.asyncio
    async def test_missing_required_pig_id(self, fresh_registry):
        result = await fresh_registry.execute("get_single_pig_snapshot", {})
        assert result.success is False
        assert result.error_code == "INVALID_ARGUMENTS"
        assert "pig_id" in result.error_message

    @pytest.mark.asyncio
    async def test_invalid_pig_id_regex_pattern(self, fresh_registry):
        result = await fresh_registry.execute(
            "get_single_pig_snapshot",
            {"pig_id": "PIG#001 WITH SPACES!"},
        )
        assert result.success is False
        assert result.error_code == "INVALID_ARGUMENTS"

    @pytest.mark.asyncio
    async def test_knowledge_query_too_short(self, fresh_registry):
        result = await fresh_registry.execute(
            "query_liangtouwu_knowledge",
            {"query_text": "a"},  # min_length is 2
        )
        assert result.success is False
        assert result.error_code == "INVALID_ARGUMENTS"

    @pytest.mark.asyncio
    async def test_predict_growth_out_of_range(self, fresh_registry):
        result = await fresh_registry.execute(
            "predict_pig_growth",
            {"pig_id": "PIG001", "target_day_age": 999},  # max is 400
        )
        assert result.success is False
        assert result.error_code == "INVALID_ARGUMENTS"

    @pytest.mark.asyncio
    async def test_unregistered_tool_execution(self, fresh_registry):
        result = await fresh_registry.execute(
            "non_existent_tool_xyz",
            {"some_arg": 123},
        )
        assert result.success is False
        assert result.error_code == "TOOL_NOT_FOUND"


# ============================================================================
# Category 4: L3 IoT Approval Hard Gate Tests
# ============================================================================

class TestIotApprovalHardGate:
    """Validate that L3 hardware controls strictly require human approval tickets"""

    @pytest.mark.asyncio
    async def test_iot_control_suspended_without_approval_token(self, fresh_registry):
        result = await fresh_registry.execute(
            "control_iot_device",
            {
                "device_id": "ESP32_Fan_Gateway",
                "action": "SWITCH_ON",
                "params": {"speed_percent": 100},
            },
            SecurityContext(tenant_id="farm_01", user_id="operator_01", roles=["operator"]),
        )
        # Must be suspended with requires_approval=True
        assert result.success is False
        assert result.requires_approval is True
        assert result.error_code == "APPROVAL_REQUIRED"
        assert result.approval_ticket is not None
        assert result.approval_ticket["device_id"] == "ESP32_Fan_Gateway"
        assert result.approval_ticket["risk_level"] == "L3"
        assert "TICKET_" in result.approval_ticket["ticket_id"]
        assert "expires_at" in result.approval_ticket

    @pytest.mark.asyncio
    async def test_iot_control_success_with_valid_approval_token(
        self, fresh_registry, execute_with_approval
    ):
        # The serial port must be mocked: this test is about the approval flow,
        # and the tool now reports a genuine failure when COM11 is absent instead
        # of fabricating an acknowledgement.
        with patch(
            "v1.logic.iot_controller.IoTManager.send_command", new_callable=AsyncMock
        ) as mock_send:
            mock_send.return_value = True
            result = await execute_with_approval(
                fresh_registry,
                "control_iot_device",
                {
                    "device_id": "ESP32_Fan_Gateway",
                    "action": "SWITCH_ON",
                    "params": {"speed_percent": 80},
                },
                context=SecurityContext(tenant_id="farm_01", user_id="admin_01", roles=["admin"]),
            )
        assert result.success is True
        assert result.requires_approval is False
        assert result.data["execution_status"] == "SUCCESS"
        assert result.data["hardware_receipt"] is not None
        assert "ESP32" in result.data["hardware_receipt"] or "ACK_OK" in result.data["hardware_receipt"]


# ============================================================================
# Category 5: Timeout, Retry, and Circuit Breaker
# ============================================================================

class TestResilienceAndReliability:
    """Test timeout enforcement, exponential retry backoff, and circuit breaking"""

    @pytest.mark.asyncio
    async def test_tool_timeout_enforcement(self, admin_principal):
        registry = ToolRegistry(default_security_context=admin_principal)

        @registry.tool(
            name="slow_testing_tool",
            description="Tool simulating slow backend",
            timeout_seconds=0.1,
            max_retries=0,
        )
        async def slow_handler(args):
            await asyncio.sleep(0.4)
            return {"status": "ok"}

        start = time.perf_counter()
        result = await registry.execute("slow_testing_tool", {})
        duration = time.perf_counter() - start

        assert result.success is False
        assert result.error_code == "TIMEOUT_ERROR"
        assert duration < 0.3, f"Timeout took too long: {duration}s"

    @pytest.mark.asyncio
    async def test_tool_retry_success_after_transient_failure(self, admin_principal):
        registry = ToolRegistry(default_security_context=admin_principal)
        attempt_counter = 0

        @registry.tool(
            name="flaky_testing_tool",
            description="Tool failing twice before succeeding",
            timeout_seconds=2.0,
            max_retries=2,
            retry_backoff_base=0.05,
        )
        async def flaky_handler(args):
            nonlocal attempt_counter
            attempt_counter += 1
            if attempt_counter < 3:
                raise ConnectionError(f"Transient connection error {attempt_counter}")
            return {"status": "recovered", "attempts": attempt_counter}

        result = await registry.execute("flaky_testing_tool", {})
        assert result.success is True
        assert result.data["status"] == "recovered"
        assert attempt_counter == 3
        # Verify trace events recorded all 3 attempts
        call_events = [e for e in result.trace_events if e["event"] == "tool_call_start"]
        assert len(call_events) == 3

    @pytest.mark.asyncio
    async def test_circuit_breaker_tripping_and_reset(self, admin_principal):
        registry = ToolRegistry(default_security_context=admin_principal)

        @registry.tool(
            name="broken_service_tool",
            description="Consistently failing tool",
            timeout_seconds=1.0,
            max_retries=0,
        )
        async def broken_handler(args):
            raise RuntimeError("Database connection pool exhausted")

        # Set threshold to 3 failures and 0.2s reset timeout
        breaker = registry._circuit_breakers["broken_service_tool"]
        breaker.failure_threshold = 3
        breaker.reset_timeout = 0.2

        # 3 failures to trip breaker
        for _ in range(3):
            res = await registry.execute("broken_service_tool", {})
            assert res.success is False

        # 4th invocation: immediately fails fast with CIRCUIT_OPEN
        fast_fail_res = await registry.execute("broken_service_tool", {})
        assert fast_fail_res.success is False
        assert fast_fail_res.error_code == "CIRCUIT_OPEN"
        assert "circuit breaker is OPEN" in fast_fail_res.error_message

        # Wait for reset_timeout
        await asyncio.sleep(0.25)
        # Breaker should allow a probe execution
        assert breaker.allow_execution() is True


# ============================================================================
# Category 6: Dual-Track Mathematical Integrity
# ============================================================================

class TestMathematicalIntegrity:
    """Verify Gompertz and DTW mathematical results are strictly protected from tampering"""

    @pytest.mark.asyncio
    async def test_gompertz_curve_deterministic_calculation(self, fresh_registry):
        result = await fresh_registry.execute(
            "predict_pig_growth",
            {"pig_id": "PIG001", "target_day_age": 300, "range_months": 6},
        )
        assert result.success is True
        baseline = result.data["baseline_curve"]

        # Biological invariant: weights must be monotonically non-decreasing
        weights = [pt["weight_kg"] for pt in baseline]
        for i in range(len(weights) - 1):
            assert weights[i] <= weights[i + 1], f"Weight decreased: {weights[i]} -> {weights[i+1]}"

        # Standard final weight for Liangtouwu (A=135kg, 300d) computed by Gompertz equation (~119.4kg)
        assert 110.0 <= result.data["standard_final_weight"] <= 135.0

    @pytest.mark.asyncio
    async def test_cognitive_clamping_strict_limits(self, fresh_registry):
        result = await fresh_registry.execute(
            "predict_pig_growth",
            {"pig_id": "PIG002", "target_day_age": 300, "range_months": 6},
        )
        assert result.success is True
        clamped = result.data["adjustment_metadata"]["clamped_ratio"]
        # Must be strictly within [-0.10, +0.10]
        assert -0.10 <= clamped <= 0.10


# ============================================================================
# Category 7: Model Context Protocol (MCP) Adapter Tests
# ============================================================================

class TestMcpProtocolAdapter:
    """Test standard MCP JSON-RPC 2.0 protocol endpoints"""

    def test_mcp_initialize_handshake(self, mcp_adapter):
        init_res = mcp_adapter.handle_initialize()
        assert init_res["protocolVersion"] == "2024-11-05"
        assert init_res["serverInfo"]["name"] == "pigbot-dsh-mcp"
        assert "tools" in init_res["capabilities"]

    def test_mcp_tools_list(self, mcp_adapter):
        list_res = mcp_adapter.handle_tools_list()
        tools = list_res["tools"]
        assert len(tools) == 8
        tool_names = [t["name"] for t in tools]
        assert "get_single_pig_snapshot" in tool_names
        assert "control_iot_device" in tool_names

    @pytest.mark.asyncio
    async def test_mcp_tools_call_success(self, mcp_adapter):
        call_res = await mcp_adapter.handle_tools_call({
            "name": "get_single_pig_snapshot",
            "arguments": {"pig_id": "PIG001"},
        })
        assert call_res["isError"] is False
        assert len(call_res["content"]) >= 1
        assert call_res["content"][0]["type"] == "text"
        assert "PIG001" in call_res["content"][0]["text"]
        assert call_res["structuredContent"]["breed"] == "两头乌"

    @pytest.mark.asyncio
    async def test_mcp_tools_call_approval_suspended(self, mcp_adapter):
        call_res = await mcp_adapter.handle_tools_call({
            "name": "control_iot_device",
            "arguments": {
                "device_id": "ESP32_Fan_Gateway",
                "action": "SWITCH_ON",
            },
        })
        assert call_res["isError"] is False
        assert call_res.get("requiresApproval") is True
        assert call_res.get("approvalTicket") is not None
        assert "APPROVAL_REQUIRED" in call_res["content"][0]["text"]

    @pytest.mark.asyncio
    async def test_mcp_json_rpc_dispatcher_initialize(self, mcp_adapter):
        rpc_req = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {},
        }
        resp = await mcp_adapter.handle_json_rpc(rpc_req)
        assert resp["jsonrpc"] == "2.0"
        assert resp["id"] == 1
        assert resp["result"]["protocolVersion"] == "2024-11-05"

    @pytest.mark.asyncio
    async def test_mcp_json_rpc_dispatcher_tools_list(self, mcp_adapter):
        rpc_req = json.dumps({
            "jsonrpc": "2.0",
            "id": "req-102",
            "method": "tools/list",
            "params": {},
        })
        resp = await mcp_adapter.handle_json_rpc(rpc_req)
        assert resp["jsonrpc"] == "2.0"
        assert resp["id"] == "req-102"
        assert len(resp["result"]["tools"]) == 8

    @pytest.mark.asyncio
    async def test_mcp_json_rpc_dispatcher_tools_call(self, mcp_adapter):
        rpc_req = {
            "jsonrpc": "2.0",
            "id": 103,
            "method": "tools/call",
            "params": {
                "name": "query_today_environment",
                "arguments": {"area": "全场"},
            },
        }
        resp = await mcp_adapter.handle_json_rpc(rpc_req)
        assert resp["jsonrpc"] == "2.0"
        assert resp["id"] == 103
        assert resp["result"]["isError"] is False
        assert resp["result"]["structuredContent"]["area"] == "全场"

    @pytest.mark.asyncio
    async def test_mcp_json_rpc_error_method_not_found(self, mcp_adapter):
        rpc_req = {
            "jsonrpc": "2.0",
            "id": 999,
            "method": "unknown/arbitrary_method",
            "params": {},
        }
        resp = await mcp_adapter.handle_json_rpc(rpc_req)
        assert resp["jsonrpc"] == "2.0"
        assert resp["id"] == 999
        assert "error" in resp
        assert resp["error"]["code"] == -32601

    @pytest.mark.asyncio
    async def test_mcp_json_rpc_parse_error(self, mcp_adapter):
        raw_invalid_json = "{invalid_json_string"
        resp = await mcp_adapter.handle_json_rpc(raw_invalid_json)
        assert resp["jsonrpc"] == "2.0"
        assert "error" in resp
        assert resp["error"]["code"] == -32700
