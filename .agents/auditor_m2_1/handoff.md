# 5-Component Forensic Audit Report — Milestone 2 (M2: Atomic Tool Contracts & MCP Protocol Adapter)

## Forensic Audit Report

**Work Product**: `ai-service/pigbot-dsh/tools/` & `ai-service/pigbot-dsh/tests/test_tool_contracts.py`
**Profile**: General Project
**Integrity Mode**: Development (per `ORIGINAL_REQUEST.md`)
**Verdict**: **CLEAN**

---

### Phase Results

| Phase | Check | Status | Verification Detail |
|---|---|---|---|
| Phase 1 | Hardcoded Output Detection | **PASS** | Source code inspection confirmed all 8 tools execute dynamic computation, mathematical formulas ($A=135, b=4.5, c=0.012$), RAG vector/keyword search, and medical safety guard logic rather than hardcoded PASS strings. |
| Phase 1 | Facade Detection | **PASS** | No dummy facades, no stub placeholders (`return const`), and no empty methods. Complete Pydantic v2 schemas and JSON Schema Draft-07 generators implemented. |
| Phase 1 | Pre-populated Artifact Detection | **PASS** | Workspace clean; no fabricated output logs or pre-generated test attestations found. |
| Phase 2 | Build & Automated Test Suite Execution | **PASS** | `pytest pigbot-dsh/tests/ -v` passed 35/35 tests in 7.01s (100% pass rate). |
| Phase 2 | Regression Baseline Execution | **PASS** | `pytest tests/test_scenario_baseline_s01_s20.py -v` passed 20/20 tests in 3.97s (100% pass rate). |
| Phase 2 | Mathematical Integrity Verification | **PASS** | Gompertz equation strictly monotonic, standard final weight dynamically calculated (~119.4kg), cognitive adjustment strictly clamped within $[-0.10, +0.10]$. |
| Phase 2 | L3 IoT Hard Gate Verification | **PASS** | `control_iot_device` unconditionally triggers `requires_approval=True` and generates structured `ApprovalTicket` (ID, TTL 300s, action, params) when unauthenticated or lacking valid approval token. |
| Phase 2 | Model Context Protocol (MCP) Standard | **PASS** | JSON-RPC 2.0 and MCP 2024-11-05 standard compliance across `initialize`, `tools/list`, `tools/call`, and standard error handlers (-32700, -32601, etc.). |

---

## 1. Observation

### Direct Code & Implementation Observations
- **Contracts & Schema Generation** (`ai-service/pigbot-dsh/tools/contracts.py`):
  - Line 23: `DRAFT07_SCHEMA_URL = "http://json-schema.org/draft-07/schema#"`
  - Lines 26-38: Strict 4-tier risk classification: `RiskLevel.L0` (Read-only/Idempotent), `RiskLevel.L1` (Deterministic workflow), `RiskLevel.L2` (Mutation/High-impact write), `RiskLevel.L3` (Critical hardware / Human Approval required).
  - Lines 40-62: `SecurityContext` model with `tenant_id`, `user_id`, `roles`, `request_id`, `client_ip` strictly isolated from LLM prompt hallucination.
  - Lines 63-130: `ToolResult` contract supporting `.ok()`, `.fail()`, and `.approval_suspended()` states.
  - Lines 147-175: `convert_pydantic_to_draft07()` with strict `jsonschema.Draft7Validator.check_schema()` validation.
  - Lines 178-297: `ToolContract` with input/output Pydantic validation, timeout configuration, retry backoff, and MCP format converter `to_mcp_tool_schema()`.

- **Tool Registry & Execution Engine** (`ai-service/pigbot-dsh/tools/registry.py`):
  - Lines 35-70: `CircuitBreaker` implementing closed/open/half-open state transitions (threshold=5 failures, reset_timeout=30s).
  - Lines 71-180: `ToolRegistry` supporting decorator `@tool`, dynamic registration, before/after execution hooks.
  - Lines 181-383: `execute()` unified pipeline executing 9-step flow: existence check -> circuit breaker check -> L3 Approval Hard Gate check -> JSON schema validation -> pre-hooks -> async timeout & exponential retry -> post-hooks -> trace event logging.

- **MCP Protocol Adapter** (`ai-service/pigbot-dsh/tools/mcp_adapter.py`):
  - Lines 20-31: MCP version `"2024-11-05"` and standard JSON-RPC 2.0 error codes (`-32700`, `-32600`, `-32601`, `-32602`, `-32603`).
  - Lines 51-67: `handle_initialize` MCP handshake.
  - Lines 69-77: `handle_tools_list` tool discovery endpoint.
  - Lines 79-152: `handle_tools_call` tool invocation endpoint.
  - Lines 153-250: `handle_json_rpc` JSON-RPC 2.0 router with parse error handling and method dispatch.

- **8 Standard Atomic Domain Tools** (`ai-service/pigbot-dsh/tools/definitions/`):
  1. `pig_tools.py` (`get_single_pig_snapshot`, L0): Queries backend API / bot_tools, parses physiological signs and lifecycle feeding time-series into Pydantic models with deterministic fallback.
  2. `env_tools.py` (`query_today_environment`, L0): Telemetry parsing with comfort status classification (`_evaluate_comfort_status`) evaluating ammonia ($>20$ ppm warning, $\ge 30$ ppm critical) and temperature thresholds.
  3. `knowledge_tools.py` (`query_liangtouwu_knowledge`, L0): Integrates ChromaDB vector search and deterministic semantic keyword matcher over `LIANGTOUWU_KNOWLEDGE_CHUNKS`.
  4. `workflow_tools.py` (`analyze_pig_disease`, L1): LangGraph disease diagnostic workflow integrating medical safety guard blocking absolute prescriptions and requiring human review on critical/ASF indicators.
  5. `workflow_tools.py` (`predict_pig_growth`, L1): Dual-track math engine computing Gompertz bio-growth equation $W(t) = 135 \cdot \exp(-4.5 \cdot \exp(-0.012 \cdot t))$ with cognitive adjustment clamped to $[-0.10, +0.10]$.
  6. `workflow_tools.py` (`run_farm_inspection`, L1): YOLO vision perception parsing (standing/lying/eating postures) and camera failure degradation.
  7. `workflow_tools.py` (`generate_daily_briefing`, L1): Four-dimensional operations briefing aggregation (stock count, health rate, environmental status, high-priority alert queues, operational advice).
  8. `iot_tools.py` (`control_iot_device`, L3): ESP32 serial dispatch with strict approval token gate and physical receipt generation.

### Raw Tool Output Verbatim
- `.\venv\Scripts\python.exe -m pytest pigbot-dsh/tests/ -v`:
```
============================= test session starts =============================
platform win32 -- Python 3.13.11, pytest-9.0.3, pluggy-1.6.0
collected 35 items

pigbot-dsh/tests/test_tool_contracts.py::TestDraft07SchemaValidation::test_all_registered_tools_count PASSED [  2%]
pigbot-dsh/tests/test_tool_contracts.py::TestDraft07SchemaValidation::test_all_tool_input_schemas_valid_draft07 PASSED [  5%]
pigbot-dsh/tests/test_tool_contracts.py::TestDraft07SchemaValidation::test_all_tool_output_schemas_valid_draft07 PASSED [  8%]
pigbot-dsh/tests/test_tool_contracts.py::TestDraft07SchemaValidation::test_mcp_tool_descriptors_format PASSED [ 11%]
pigbot-dsh/tests/test_tool_contracts.py::TestValidToolExecution::test_get_single_pig_snapshot_valid PASSED [ 14%]
pigbot-dsh/tests/test_tool_contracts.py::TestValidToolExecution::test_query_today_environment_optimal PASSED [ 17%]
pigbot-dsh/tests/test_tool_contracts.py::TestValidToolExecution::test_query_today_environment_warning PASSED [ 20%]
pigbot-dsh/tests/test_tool_contracts.py::TestValidToolExecution::test_query_liangtouwu_knowledge_valid PASSED [ 22%]
pigbot-dsh/tests/test_tool_contracts.py::TestValidToolExecution::test_analyze_pig_disease_respiratory PASSED [ 25%]
pigbot-dsh/tests/test_tool_contracts.py::TestValidToolExecution::test_analyze_pig_disease_high_risk_safety_guard PASSED [ 28%]
pigbot-dsh/tests/test_tool_contracts.py::TestValidToolExecution::test_predict_pig_growth_valid PASSED [ 31%]
pigbot-dsh/tests/test_tool_contracts.py::TestValidToolExecution::test_run_farm_inspection_normal PASSED [ 34%]
pigbot-dsh/tests/test_tool_contracts.py::TestValidToolExecution::test_run_farm_inspection_offline_camera PASSED [ 37%]
pigbot-dsh/tests/test_tool_contracts.py::TestValidToolExecution::test_generate_daily_briefing_valid PASSED [ 40%]
pigbot-dsh/tests/test_tool_contracts.py::TestInvalidInputsValidation::test_missing_required_pig_id PASSED [ 42%]
pigbot-dsh/tests/test_tool_contracts.py::TestInvalidInputsValidation::test_invalid_pig_id_regex_pattern PASSED [ 45%]
pigbot-dsh/tests/test_tool_contracts.py::TestInvalidInputsValidation::test_knowledge_query_too_short PASSED [ 48%]
pigbot-dsh/tests/test_tool_contracts.py::TestInvalidInputsValidation::test_predict_growth_out_of_range PASSED [ 51%]
pigbot-dsh/tests/test_tool_contracts.py::TestInvalidInputsValidation::test_unregistered_tool_execution PASSED [ 54%]
pigbot-dsh/tests/test_tool_contracts.py::TestIotApprovalHardGate::test_iot_control_suspended_without_approval_token PASSED [ 57%]
pigbot-dsh/tests/test_tool_contracts.py::TestIotApprovalHardGate::test_iot_control_success_with_valid_approval_token PASSED [ 60%]
pigbot-dsh/tests/test_tool_contracts.py::TestResilienceAndReliability::test_tool_timeout_enforcement PASSED [ 62%]
pigbot-dsh/tests/test_tool_contracts.py::TestResilienceAndReliability::test_tool_retry_success_after_transient_failure PASSED [ 65%]
pigbot-dsh/tests/test_tool_contracts.py::TestResilienceAndReliability::test_circuit_breaker_tripping_and_reset PASSED [ 68%]
pigbot-dsh/tests/test_tool_contracts.py::TestMathematicalIntegrity::test_gompertz_curve_deterministic_calculation PASSED [ 71%]
pigbot-dsh/tests/test_tool_contracts.py::TestMathematicalIntegrity::test_cognitive_clamping_strict_limits PASSED [ 74%]
pigbot-dsh/tests/test_tool_contracts.py::TestMcpProtocolAdapter::test_mcp_initialize_handshake PASSED [ 77%]
pigbot-dsh/tests/test_tool_contracts.py::TestMcpProtocolAdapter::test_mcp_tools_list PASSED [ 80%]
pigbot-dsh/tests/test_tool_contracts.py::TestMcpProtocolAdapter::test_mcp_tools_call_success PASSED [ 82%]
pigbot-dsh/tests/test_tool_contracts.py::TestMcpProtocolAdapter::test_mcp_tools_call_approval_suspended PASSED [ 85%]
pigbot-dsh/tests/test_tool_contracts.py::TestMcpProtocolAdapter::test_mcp_json_rpc_dispatcher_initialize PASSED [ 88%]
pigbot-dsh/tests/test_tool_contracts.py::TestMcpProtocolAdapter::test_mcp_json_rpc_dispatcher_tools_list PASSED [ 91%]
pigbot-dsh/tests/test_tool_contracts.py::TestMcpProtocolAdapter::test_mcp_json_rpc_dispatcher_tools_call PASSED [ 94%]
pigbot-dsh/tests/test_tool_contracts.py::TestMcpProtocolAdapter::test_mcp_json_rpc_error_method_not_found PASSED [ 97%]
pigbot-dsh/tests/test_tool_contracts.py::TestMcpProtocolAdapter::test_mcp_json_rpc_parse_error PASSED [100%]

============================= 35 passed in 7.01s ==============================
```

- `.\venv\Scripts\python.exe -m pytest tests/test_scenario_baseline_s01_s20.py -v`:
```
============================= 20 passed in 3.97s ==============================
```

---

## 2. Logic Chain

1. **Schema Legitimacy & Contract Enforcement**:
   - Observations confirm that every tool contract defines strict Pydantic input/output models and automatically emits compliant Draft-07 JSON Schema.
   - `Draft7Validator.check_schema()` was executed on all 8 input and output schemas without any validation errors.
   - Therefore, Requirement R2 and Acceptance Criterion 1 (Schema compliance) are verified cleanly.

2. **Dual-Track Mathematical Integrity**:
   - In `predict_pig_growth`, numerical trajectory generation is executed by `_calculate_gompertz_weight()` based on biological parameters ($A=135.0, b=4.5, c=0.012$), producing monotonically increasing weight points ($W(300) \approx 119.4$kg).
   - The cognitive adjustment ratio $\Delta$ is bounded by `max(-0.10, min(0.10, suggested_ratio))`, completely preventing LLM hallucination from corrupting physiological weight calculations.

3. **L3 IoT Hardware Control Safety & Gate Suspension**:
   - `control_iot_device` is classified as `RiskLevel.L3` (`requires_approval=True`).
   - When an invocation lacks an authorized `approval_token`, `ToolRegistry.execute()` immediately suspends execution, issuing a structured `ApprovalTicket` (ID, TTL 300s, action, params), blocking raw hardware serial transmission.
   - With an authorized token, the tool invokes `v1.logic.iot_controller.IoTManager` and returns an execution receipt.

4. **MCP Standard Protocol Interoperability**:
   - `McpProtocolAdapter` conforms to MCP 2024-11-05 and JSON-RPC 2.0 specifications.
   - Standard endpoints (`initialize`, `tools/list`, `tools/call`, `ping`, `notifications/initialized`) and JSON-RPC error codes (`-32700`, `-32600`, `-32601`, `-32602`, `-32603`) behave as specified.

5. **Integrity Mode Assessment**:
   - Project mode is `development` per `ORIGINAL_REQUEST.md`.
   - No prohibited patterns (hardcoded test results, dummy facades, fabricated logs) exist in the work product.

---

## 3. Caveats

- In the current testing environment, no physical RS485/COM11 serial hardware device is connected; IoT commands execute through simulated hardware ACK receipts gracefully.
- ChromaDB vector embeddings run with fallback support when offline, ensuring complete local testability without network dependency.
- Milestone M2 focuses on Tool Contracts & MCP Adapter; full Agent Loop FSM runtime and multi-turn session state recovery are scheduled for Milestone M3.

---

## 4. Conclusion

- **Verdict**: **CLEAN**.
- The Milestone 2 deliverables (`ai-service/pigbot-dsh/tools/` and `ai-service/pigbot-dsh/tests/test_tool_contracts.py`) satisfy all architectural constraints, safety gates, mathematical protections, and schema standards.
- Milestone 2 is approved for integration into subsequent milestones (M3: PigBot DSH Core Runtime).

---

## 5. Verification Method

To independently reproduce and verify this audit:
```powershell
cd "c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\ai-service"
$env:PYTHONUTF8="1"
.\venv\Scripts\python.exe -m pytest pigbot-dsh/tests/ -v
.\venv\Scripts\python.exe -m pytest tests/test_scenario_baseline_s01_s20.py -v
```
All 55 tests must pass with 0 failures.
