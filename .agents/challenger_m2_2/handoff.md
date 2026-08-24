# Adversarial Verification Report: Milestone 2 (M2)

**Milestone**: M2 - Atomic Tool Contracts & MCP Protocol Adapter  
**Role**: Empirical Challenger (critic, specialist)  
**Timestamp**: 2026-08-22T07:26:00Z  
**Verdict**: **REJECT** (Found 2 Critical/High Vulnerabilities in IoT Hard Gate & JSON-RPC Adapter)

---

## 1. Observation

Direct empirical evidence obtained from executing pytest test suites in PowerShell with `$env:PYTHONUTF8="1"`:

### Observation 1: IoT Hard Gate Prefix Matching Vulnerability
- **Target File**: `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\ai-service\pigbot-dsh\tools\registry.py` (lines 228-237)
- **Source Code**:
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
- **Empirical Test Command**:
  `$env:PYTHONUTF8="1"; pytest ai-service/pigbot-dsh/tests/test_m2_adversarial_challenge.py -k "test_fake_approval_tokens_fail_and_suspend" -v`
- **Verbatim Error & Failure Output**:
  ```
  FAILED ai-service/pigbot-dsh/tests/test_m2_adversarial_challenge.py::TestIotApprovalGateSecurityAdversarial::test_fake_approval_tokens_fail_and_suspend[AUTH_APPROVED_]
  FAILED ai-service/pigbot-dsh/tests/test_m2_adversarial_challenge.py::TestIotApprovalGateSecurityAdversarial::test_fake_approval_tokens_fail_and_suspend[AUTH_APPROVED_DROP_TABLE]

  AssertionError: assert True is False
   + where True = ToolResult(success=True, data={'device_id': 'ESP32_Fan_Gateway', 'action': 'SWITCH_ON', 'execution_status': 'SUCCESS', 'hardware_receipt': "ESP32_SERIAL_COM11_ACK_OK: cmd '1' (SWITCH_ON) dispatched to ESP32_Fan_Gateway", ...}, requires_approval=False, approval_ticket=None).success
  ERROR v1.logic.iot_controller: 打开串口 COM11 失败: could not open port 'COM11': FileNotFoundError(2, '系统找不到指定的文件。', None, 2)
  ```

### Observation 2: MCP JSON-RPC 2.0 Primitive String Parser Crash
- **Target File**: `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\ai-service\pigbot-dsh\tools\mcp_adapter.py` (lines 164-188)
- **Source Code**:
  ```python
  if isinstance(request_payload, str):
      try:
          data = json.loads(request_payload)
      except Exception as e:
          return {...} # parse error
  ...
  req_id = data.get("id")
  ```
- **Empirical Test Command**:
  `$env:PYTHONUTF8="1"; pytest ai-service/pigbot-dsh/tests/test_m2_adversarial_challenge.py -k "test_malformed_json_strings_return_parse_or_invalid_request_error" -v`
- **Verbatim Error & Failure Output**:
  ```
  FAILED ai-service/pigbot-dsh/tests/test_m2_adversarial_challenge.py::TestJsonRpcAdversarialProbing::test_malformed_json_strings_return_parse_or_invalid_request_error[null]
  FAILED ai-service/pigbot-dsh/tests/test_m2_adversarial_challenge.py::TestJsonRpcAdversarialProbing::test_malformed_json_strings_return_parse_or_invalid_request_error[12345]
  FAILED ai-service/pigbot-dsh/tests/test_m2_adversarial_challenge.py::TestJsonRpcAdversarialProbing::test_malformed_json_strings_return_parse_or_invalid_request_error["pure_string"]
  FAILED ai-service/pigbot-dsh/tests/test_m2_adversarial_challenge.py::TestJsonRpcAdversarialProbing::test_malformed_json_strings_return_parse_or_invalid_request_error[true]

  AttributeError: 'bool' object has no attribute 'get'
  AttributeError: 'NoneType' object has no attribute 'get'
  ```

### Observation 3: Gompertz/DTW Parameter Boundary Protections
- **Target File**: `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\ai-service\pigbot-dsh\tools\definitions\workflow_tools.py`
- **Empirical Test Command**:
  `$env:PYTHONUTF8="1"; pytest ai-service/pigbot-dsh/tests/test_adversarial_m2.py -k "TestAdversarialGompertzAndGrowthPrediction" -v`
- **Result**:
  All 33 boundary tests passed (100% pass).
  - Day age boundary: inputs `target_day_age < 60` or `> 400` are strictly rejected with `INVALID_ARGUMENTS`.
  - Range months boundary: inputs `range_months < 1` or `> 12` are strictly rejected.
  - Monotonicity invariant: baseline curve $W(t_{i+1}) \ge W(t_i)$ verified across all valid parameter spaces.
  - Cognitive clamping: ratio is strictly constrained within $[-0.10, +0.10]$.

---

## 2. Logic Chain

1. **IoT Approval Hard Gate Breach**:
   - **Premise (R5 / PROJECT.md F11)**: High-risk IoT control operations (`control_iot_device`) must strictly enforce human approval gate and physically block hardware serial actuation unless verified by a valid HMAC / backend approval receipt.
   - **Observation 1**: `registry.py` accepts any token beginning with `"AUTH_APPROVED_"` or `"TICKET_APPROVAL_"`.
   - **Attack Scenario**: Passing `approval_token="AUTH_APPROVED_DROP_TABLE"` or `approval_token="AUTH_APPROVED_"` bypasses `requires_approval=True`, marks `success=True`, and immediately triggers `IoTManager.send_command` to dispatch serial signals to hardware.
   - **Inference**: The gate is trivially forgeable by prompt injection or model hallucination, creating an immediate physical actuation risk.

2. **JSON-RPC 2.0 Compliance Failure**:
   - **Premise (PROJECT.md Interface Contract 1)**: The MCP adapter must strictly conform to JSON-RPC 2.0 specifications. Non-object JSON inputs (like `"true"`, `"null"`, `"123"`) must return `JSONRPC_INVALID_REQUEST (-32600)`.
   - **Observation 2**: When `request_payload` is a JSON string of a primitive, `json.loads` produces a non-dict (`bool`, `int`, `None`). Line 188 attempts `data.get("id")`, crashing with unhandled `AttributeError`.
   - **Inference**: The MCP server crashes / returns internal error on malformed JSON-RPC payloads.

3. **Gompertz/DTW Robustness**:
   - **Observation 3**: Pydantic models `PredictPigGrowthInput` and `PredictPigGrowthOutput` strictly bound parameters and protect Gompertz mathematical output from cognitive tampering.

---

## 3. Caveats

- Tests were run in local mock/development mode where physical serial port `COM11` was simulated or caught as `FileNotFoundError(COM11)`.
- Vector search with ChromaDB in `query_liangtouwu_knowledge` uses synchronous SQLite, which should be wrapped in `asyncio.to_thread` for high concurrency workloads.

---

## 4. Conclusion

**Verdict: REJECT**

Milestone 2 cannot be approved in its current state due to:
1. **[CRITICAL] IoT Approval Gate Security Vulnerability**: Loose prefix check allows arbitrary tokens (e.g. `AUTH_APPROVED_FAKE`) to actuate hardware serial commands without genuine human confirmation.
2. **[MEDIUM] MCP Adapter JSON-RPC Parser Crash**: Primitive JSON strings trigger unhandled `AttributeError`.

**Action Items for Developer**:
1. In `ai-service/pigbot-dsh/tools/registry.py`: Replace `startswith("AUTH_APPROVED_")` with strict token format validation (e.g. regex `^AUTH_APPROVED_[A-Fa-f0-9]{8,}$` and verification against valid active session tickets / signed receipts).
2. In `ai-service/pigbot-dsh/tools/mcp_adapter.py`: Add `if not isinstance(data, dict): return {"jsonrpc": "2.0", "id": None, "error": {"code": JSONRPC_INVALID_REQUEST, "message": "Invalid Request: payload must be a JSON object"}}` immediately after `json.loads`.

---

## 5. Verification Method

To independently reproduce the failures:
```powershell
$env:PYTHONUTF8="1"
pytest ai-service/pigbot-dsh/tests/test_m2_adversarial_challenge.py -k "test_fake_approval_tokens_fail_and_suspend or test_malformed_json_strings_return_parse_or_invalid_request_error" -v
```
When fixes are applied, run full suite:
```powershell
$env:PYTHONUTF8="1"
pytest ai-service/pigbot-dsh/tests/ -v
```
All tests must pass 100%.
