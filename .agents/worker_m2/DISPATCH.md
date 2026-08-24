# DISPATCH — 2026-08-22T07:14:23Z

## Assignment
You are a Worker implementing Milestone 2 (M2: Atomic Tool Contracts & MCP Protocol Adapter) of the PigBot DeepSeek Harness (DSH) Architecture Refactoring project.

# Working Directory
`c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\.agents\worker_m2`

# Mandatory Inputs
- `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\.agents\ORIGINAL_REQUEST.md`
- `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\PROJECT.md`
- `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\.agents\explorer_survey_2\survey_specs_contracts.md`
- `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\.agents\explorer_survey_3\survey_dsh_architecture.md`

# File Ownership
You own:
- `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\ai-service\pigbot-dsh\tools\` (all files within)
- `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\ai-service\pigbot-dsh\tests\test_tool_contracts.py`

# Mandatory Integrity Warning
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_preview_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

# Implementation Requirements
1. Create directory structure for `ai-service/pigbot-dsh/tools/`:
   - `contracts.py`: Strict `ToolContract`, `ToolParameter`, `ToolResult`, `SecurityContext`, `RiskLevel` (L0/L1/L2/L3), JSON Schema Draft-07 generation, timeout, retry, and side-effect metadata.
   - `registry.py`: `ToolRegistry` with `@tool`, `register_tool`, `get_tool`, `list_tools`, parameter validation, and execution hooks.
   - `mcp_adapter.py`: MCP (Model Context Protocol) standard JSON-RPC protocol adapter, converting ToolRegistry tools to MCP tools and handling MCP requests.
   - `definitions/`: Implement the 8 atomic tools wrapping domain logic cleanly:
     - `pig_tools.py`: `get_single_pig_snapshot`
     - `env_tools.py`: `query_today_environment`
     - `knowledge_tools.py`: `query_liangtouwu_knowledge`
     - `workflow_tools.py`: `analyze_pig_disease`, `predict_pig_growth`, `run_farm_inspection`, `generate_daily_briefing`
     - `iot_tools.py`: `control_iot_device` (L3 High-Risk with `requires_approval=True`)
2. Implement comprehensive unit and contract tests in `ai-service/pigbot-dsh/tests/test_tool_contracts.py`:
   - Test JSON Schema validation for all tools (100% valid Draft-07).
   - Test execution with valid and invalid inputs.
   - Test MCP adapter tool discovery and invocation.
   - Test timeout and error handling.
3. Run tests using PowerShell with `$env:PYTHONUTF8="1"`:
   ```powershell
   cd "c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\ai-service"
   $env:PYTHONUTF8="1"
   .\venv\Scripts\python.exe -m pytest pigbot-dsh/tests/ -v
   ```
4. Write your `handoff.md` in `.agents/worker_m2/` and notify orchestrator via send_message.
