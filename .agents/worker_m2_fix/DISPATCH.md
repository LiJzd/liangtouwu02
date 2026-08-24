## 2026-08-22T07:26:10Z

You are a Worker responsible for Milestone 2 Remediation (M2: Tool Contracts & MCP Protocol Adapter Fixes) of the PigBot DeepSeek Harness (DSH) Architecture Refactoring project.

# Working Directory
`c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\.agents\worker_m2_fix`

# Mandatory Inputs
- `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\.agents\ORIGINAL_REQUEST.md`
- `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\PROJECT.md`
- `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\.agents\challenger_m2_1\handoff.md`
- `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\.agents\challenger_m2_2\handoff.md`
- `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\ai-service\pigbot-dsh\tests\test_m2_adversarial_challenge.py`

# File Ownership
You own:
- `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\ai-service\pigbot-dsh\tools\mcp_adapter.py`
- `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\ai-service\pigbot-dsh\tools\registry.py`
- `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\ai-service\pigbot-dsh\tools\definitions\iot_tools.py`

# Mandatory Integrity Warning
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_preview_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

# Concrete Fix Requirements
1. `ai-service/pigbot-dsh/tools/mcp_adapter.py`:
   - In `handle_json_rpc`, after `json.loads(request_payload)`, immediately check `if not isinstance(data, dict):` and return standard JSON-RPC 2.0 error:
     ```python
     return {
         "jsonrpc": "2.0",
         "error": {"code": -32600, "message": "Invalid Request: Expected a JSON object"},
         "id": None
     }
     ```
2. `ai-service/pigbot-dsh/tools/registry.py`:
   - In `execute`, validate `if not isinstance(arguments, dict):` before processing.
   - For L3 tools requiring approval (`requires_approval=True`):
     Fix the token validation: REMOVE loose `.startswith("AUTH_APPROVED_")` / `.startswith("TICKET_APPROVAL_")` string checks!
     Implement genuine token verification:
     Verify regex format `^AUTH_APPROVED_[A-Fa-f0-9]{16,64}$` or validate HMAC-SHA256 signature against ticket metadata and secret key. Forged or arbitrary prefix strings must be rejected as invalid tokens (`is_token_valid = False`), keeping `requires_approval = True`.
3. Execute all tests:
   ```powershell
   cd "c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\ai-service"
   $env:PYTHONUTF8="1"
   .\venv\Scripts\python.exe -m pytest pigbot-dsh/tests/ -v
   ```
4. Write `handoff.md` in `.agents/worker_m2_fix/` and notify orchestrator via send_message.
