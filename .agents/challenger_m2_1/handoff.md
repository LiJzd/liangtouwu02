# 5-Component Handoff Report — Milestone 2 Adversarial Challenge

- **Milestone**: M2 (Atomic Tool Contracts & MCP Protocol Adapter)
- **Role**: Empirical Challenger (critic, specialist)
- **Explicit Verdict**: **`REJECT`** (Fixes Required)

---

## 1. Observation

Adversarial stress-testing of Milestone 2 was conducted using an empirical test harness (`ai-service/pigbot-dsh/tests/test_m2_adversarial_challenge.py`) comprising 101 test scenarios across 6 failure domains.

### Confirmed Empirical Defects:

#### Defect 1 (CRITICAL — Crash on Non-Object JSON-RPC 2.0 Payloads)
- **File**: `ai-service/pigbot-dsh/tools/mcp_adapter.py`, Lines 164–188
- **Code**:
  ```python
  if isinstance(request_payload, str):
      try:
          data = json.loads(request_payload)
      except Exception as e: ...
  elif isinstance(request_payload, dict):
      data = request_payload
  ...
  req_id = data.get("id")
  ```
- **Observed Failure**:
  Passing valid JSON strings representing non-objects (e.g. `"true"`, `"12345"`, `'"pure_string"'`, `"null"`, `"[1, 2, 3]"`) parses into `bool`, `int`, `str`, `NoneType`, or `list`.
  Line 188 immediately executes `data.get("id")` without verifying `isinstance(data, dict)`.
- **Verbatim Error**:
  ```text
  AttributeError: 'bool' object has no attribute 'get'
  AttributeError: 'list' object has no attribute 'get'
  AttributeError: 'str' object has no attribute 'get'
  AttributeError: 'int' object has no attribute 'get'
  AttributeError: 'NoneType' object has no attribute 'get'
  ```
- **Standard Requirement**: Under JSON-RPC 2.0 Specification, non-object JSON requests MUST return a standard error object with code `-32600` (`Invalid Request: payload must be a JSON object`), rather than raising an uncaught Python `AttributeError`.

---

#### Defect 2 (HIGH — Crash on Non-Dictionary Arguments to `ToolRegistry.execute`)
- **File**: `ai-service/pigbot-dsh/tools/registry.py`, Lines 199 & 227
- **Code**:
  ```python
  args = arguments if arguments is not None else {}
  ...
  if contract.requires_approval or contract.risk_level == RiskLevel.L3:
      approval_token = args.get("approval_token")  # <--- Crashes if args is not a dict
  ```
- **Observed Failure**:
  When `ToolRegistry.execute(tool_name, arguments)` is invoked with non-dict parameters (e.g. `arguments="string_args"` or `arguments=[1, 2]`), the L3 hard gate check evaluates `args.get("approval_token")` BEFORE reaching `contract.validate_input(args)`.
- **Verbatim Error**:
  ```text
  AttributeError: 'str' object has no attribute 'get'
  AttributeError: 'list' object has no attribute 'get'
  ```
- **Standard Requirement**: Non-dict arguments must be intercepted gracefully and return `ToolResult.fail(..., error_code="INVALID_ARGUMENTS")`.

---

#### Defect 3 (CRITICAL / SECURITY — Insecure L3 IoT Hard Gate Approval Token Validation)
- **File**: `ai-service/pigbot-dsh/tools/registry.py`, Lines 228–236
- **Code**:
  ```python
  approval_token = args.get("approval_token")
  is_token_valid = bool(
      approval_token
      and isinstance(approval_token, str)
      and (
          approval_token.startswith("AUTH_APPROVED_")
          or approval_token.startswith("TICKET_APPROVAL_")
          or approval_token == "MOCK_VALID_APPROVAL_TOKEN_ADMIN"
      )
  )
  ```
- **Observed Failure**:
  Any forged or hallucinated token with prefix `AUTH_APPROVED_` (e.g. `"AUTH_APPROVED_"`, `"AUTH_APPROVED_DROP_TABLE"`, `"AUTH_APPROVED_ANY_RANDOM_STRING"`) passes validation unconditionally, bypassing human approval confirmation and executing physical hardware commands.
- **Verbatim Test Failure**:
  `test_fake_approval_tokens_fail_and_suspend[AUTH_APPROVED_DROP_TABLE]` returned `ToolResult.success=True`, executing simulated ESP32 dispatch instead of suspending with `requires_approval=True`.
- **Standard Requirement**: Per `PROJECT.md` Section 3 (IoT Approval Hard Gate) and `ORIGINAL_REQUEST.md` R5, L3 actions require verification against an issued pending ticket registry with HMAC/TTL checks, not loose string prefix matching.

---

## 2. Logic Chain

1. **Observation 1 & 2** establish that both the JSON-RPC adapter (`mcp_adapter.py`) and the registry dispatcher (`registry.py`) contain missing type guards that allow malicious or malformed input types to cause uncaught runtime exceptions (`AttributeError`) instead of structured protocol error codes.
2. **Observation 3** proves that the L3 IoT security gate in `registry.py` possesses an authentication bypass vulnerability: because it validates tokens via `.startswith("AUTH_APPROVED_")`, any arbitrary string beginning with that prefix will fool the gate into executing physical IoT mutations without actual user authorization.
3. Therefore, the implementation in its current state fails the security and robustness requirements of `PROJECT.md` (F02, F03, F11) and `ORIGINAL_REQUEST.md` (R2, R5).

---

## 3. Caveats

- **Robust Components**:
  - The Circuit Breaker logic (`registry.py:35-70`) demonstrated excellent failure count isolation across distinct tools and sustained 50 concurrent fast-fail invocations under 0.2 seconds.
  - The Mathematical Integrity protections (`workflow_tools.py:207-265`) strictly enforced Gompertz monotonic growth and clamped cognitive adjustments to $[-0.10, +0.10]$.
  - The Draft-07 JSON Schema conversions and Pydantic validation across all 8 domain tools strictly reject invalid parameter boundaries and forbidden extra keys (`extra="forbid"`).
- **Physical Hardware**: No physical ESP32 COM port is connected in the CI/test environment; hardware commands operate via mock fallback.

---

## 4. Conclusion

- **Verdict**: **`REJECT`**
- **Actionable Remediation Required**:
  1. **Fix `mcp_adapter.py`**: Add `if not isinstance(data, dict): return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request: payload must be a JSON object"}}` immediately after `json.loads`.
  2. **Fix `registry.py`**:
     - Check `if not isinstance(args, dict): return ToolResult.fail("Arguments must be a dictionary", error_code="INVALID_ARGUMENTS")` at the very beginning of `execute()`.
     - Implement proper ticket / token validation for L3 operations (e.g. matching an issued ticket ID format with valid suffix and non-empty payload, or checking against an active ticket store) rather than a permissive prefix match.

---

## 5. Verification Method

To reproduce all observations and verify the remediation independently:

```powershell
cd "c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\ai-service"
$env:PYTHONUTF8="1"

# 1. Run the challenger adversarial suite (exposing the 6 defect cases):
.\venv\Scripts\python.exe -m pytest pigbot-dsh/tests/test_m2_adversarial_challenge.py -v

# 2. Run the existing unit & baseline regression tests:
.\venv\Scripts\python.exe -m pytest pigbot-dsh/tests/test_tool_contracts.py tests/test_scenario_baseline_s01_s20.py -v
```
