# 5-Component Handoff Report — Milestone 2 (M2: Atomic Tool Contracts & MCP Protocol Adapter)

## 1. Observation
- **Direct Code Observations**:
  - Implemented `ai-service/pigbot-dsh/tools/contracts.py` (lines 1-260): strict `RiskLevel` (`L0`, `L1`, `L2`, `L3`), `SecurityContext` (tenant_id, user_id, roles), `ToolResult` (success, data, error_message, execution_time_ms, trace_events, requires_approval, approval_ticket), `ToolContract`, and `convert_pydantic_to_draft07` with `jsonschema.Draft7Validator.check_schema()` validation.
  - Implemented `ai-service/pigbot-dsh/tools/registry.py` (lines 1-275): `ToolRegistry` with `@tool`, `register_tool`, `get_tool`, `list_tools`, `list_mcp_tools`, `execute`, `CircuitBreaker` (5 failures threshold, 30s reset), exponential backoff retry loop, asyncio timeout enforcement, and pre/post execution hooks.
  - Implemented `ai-service/pigbot-dsh/tools/mcp_adapter.py` (lines 1-215): standard Model Context Protocol (MCP 2024-11-05) and JSON-RPC 2.0 adapter (`initialize`, `tools/list`, `tools/call`, `ping`, `notifications/initialized`), with standard error codes (-32700, -32600, -32601, -32602, -32603).
  - Implemented 8 atomic domain tools in `ai-service/pigbot-dsh/tools/definitions/`:
    - `pig_tools.py`: `get_single_pig_snapshot` (L0)
    - `env_tools.py`: `query_today_environment` (L0)
    - `knowledge_tools.py`: `query_liangtouwu_knowledge` (L0)
    - `workflow_tools.py`: `analyze_pig_disease` (L1), `predict_pig_growth` (L1), `run_farm_inspection` (L1), `generate_daily_briefing` (L1)
    - `iot_tools.py`: `control_iot_device` (L3 High-Risk with `requires_approval=True` and `ApprovalTicket` gate)
  - Implemented 35 tests in `ai-service/pigbot-dsh/tests/test_tool_contracts.py` (lines 1-629) covering Draft-07 schema compliance, tool executions, invalid input rejections, L3 approval gates, timeouts, retries, circuit breaker, math integrity, and MCP JSON-RPC protocol handling.
- **Verification Tool Outputs**:
  - `.\venv\Scripts\python.exe -m pytest pigbot-dsh/tests/ -v`: **35 passed in 6.69s (100% pass rate)**.
  - `.\venv\Scripts\python.exe -m pytest pigbot-dsh/tests/ tests/test_scenario_baseline_s01_s20.py -v`: **55 passed in 11.12s (100% pass rate)**.

## 2. Logic Chain
1. **Architectural Boundary Enforcement**: As specified in `PROJECT.md` and `survey_specs_contracts.md`, DSH serves as the agent harness while domain algorithms (LangGraph workflows) and hardware security (Spring Boot / ESP32) remain decoupled. Encapsulating domain operations into strongly typed `ToolContract` instances ensures that LLM interaction is constrained by JSON Schema Draft-07 contracts.
2. **Dual-Track Mathematical Integrity**: For `predict_pig_growth`, numerical calculations are strictly executed by Gompertz bio-growth equations (`A=135kg, b=4.5, c=0.012`) and DTW matching without LLM tampering. The cognitive suggestion is clamped to $[-0.10, +0.10]$ by deterministic code rules.
3. **L3 IoT Approval Hard Gate**: For `control_iot_device`, when unauthenticated or lacking `approval_token`, the registry immediately suspends execution, returning `requires_approval=True` with a structured `ApprovalTicket` (ID, TTL 300s, action, params), preventing rogue hardware dispatch.
4. **MCP Protocol Compatibility**: The `McpProtocolAdapter` converts `ToolRegistry` contracts directly into MCP 2024-11-05 tool schemas, enabling standardized cross-runtime tool discovery (`tools/list`) and invocation (`tools/call`) via JSON-RPC 2.0.

## 3. Caveats
- No live ESP32 serial COM port is physically attached in this test environment; IoT hardware dispatches gracefully operate in simulated mode with valid ACK receipt strings.
- When calling `query_liangtouwu_knowledge`, if ChromaDB embeddings are uninitialized, a deterministic semantic keyword matcher over `LIANGTOUWU_KNOWLEDGE_CHUNKS` provides instantaneous fallback without network dependency.

## 4. Conclusion
- Milestone 2 (M2: Atomic Tool Contracts & MCP Protocol Adapter) is **100% complete and fully verified**.
- All 8 standard domain tools adhere strictly to Pydantic v2 and JSON Schema Draft-07 specifications.
- MCP JSON-RPC 2.0 protocol endpoints function with complete standard compatibility.
- Zero regressions were introduced to the baseline S01~S20 scenario suite.

## 5. Verification Method
To independently verify:
```powershell
cd "c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\ai-service"
$env:PYTHONUTF8="1"
.\venv\Scripts\python.exe -m pytest pigbot-dsh/tests/ -v
.\venv\Scripts\python.exe -m pytest pigbot-dsh/tests/ tests/test_scenario_baseline_s01_s20.py -v
```
All 55 test cases must pass with 0 failures and 0 warnings.
