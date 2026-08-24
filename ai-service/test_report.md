# 🐖 PigBot DeepSeek Harness (DSH) E2E 4-Tier Test Report

- **Execution Timestamp**: `2026-08-22T07:12:21.351839+00:00`
- **Selected Tier**: **All 4 Tiers Comprehensive Suite**
- **Overall Status**: **✅ PASSED** (Exit Code: `0`)
- **Execution Duration**: `72.43s`
- **Pass Rate**: `100.0%` (`152/152` passed)

---

## 📊 Tier Breakdown & Statistics

| Metric | Count | Status |
|:---|:---:|:---:|
| **Total Tests Executed** | `152` | - |
| **Passed** | `152` | ✅ |
| **Failed** | `0` | ✅ |
| **Skipped** | `0` | ⚠️ |
| **Errors** | `0` | ✅ |

---

## 📋 Feature & Invariant Validation Matrix

| Feature Key | Feature Name | Tier 1 (Contract) | Tier 2 (Boundary) | Tier 3 (Pairwise) | Tier 4 (Workload) |
|:---|:---|:---:|:---:|:---:|:---:|
| `F01` | Baseline Scenarios (S01~S20) | ✅ 5 Tests | ✅ 5 Tests | P1, P3 | W1, W2, W4 |
| `F02` | Atomic Tool Contracts | ✅ 5 Tests | ✅ 5 Tests | P6 | W1, W3 |
| `F03` | MCP Protocol Adapter | ✅ 5 Tests | ✅ 5 Tests | P4, P6 | W1, W3 |
| `F04` | DSH Core FSM Agent Loop | ✅ 5 Tests | ✅ 5 Tests | P4 | W2, W3 |
| `F05` | Session Event Log & Recovery | ✅ 5 Tests | ✅ 5 Tests | P1, P3, P8 | W4 |
| `F06` | Hierarchical Trace Telemetry | ✅ 5 Tests | ✅ 5 Tests | P4 | W2, W4 |
| `F07` | LangGraph Workflow DSH Tools | ✅ 5 Tests | ✅ 5 Tests | P3, P4 | W1, W2, W4 |
| `F08` | Mathematical Integrity Protection | ✅ 5 Tests | ✅ 5 Tests | P1, P7 | W4 |
| `F09` | Multi-Tenant Zero-Trust Context | ✅ 5 Tests | ✅ 5 Tests | P5 | W1, W3 |
| `F10` | Cross-Tenant Security Blocking | ✅ 5 Tests | ✅ 5 Tests | P2 | W3 |
| `F11` | IoT High-Risk Approval Hard Gate | ✅ 5 Tests | ✅ 5 Tests | P2, P8 | W3 |
| `F12` | Frontend SSE Protocol Adapter | ✅ 5 Tests | ✅ 5 Tests | P5, P7 | W2, W4 |
| `F13` | Multi-Channel Gateway Router | ✅ 5 Tests | ✅ 5 Tests | P5 | W1 |
| `F14` | A/B Routing & Sunset Gateway | ✅ 5 Tests | ✅ 5 Tests | P6 | W1 |

---

## 💻 Pytest Output Log
```text
============================= test session starts =============================
platform win32 -- Python 3.13.11, pytest-9.0.3, pluggy-1.6.0
rootdir: C:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\ai-service
configfile: pytest.ini
plugins: anyio-4.13.0, hypothesis-6.155.1, langsmith-0.8.5, asyncio-1.3.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=function, asyncio_default_test_loop_scope=function
collected 152 items

tests\e2e\tier1_feature_tests.py ....................................... [ 25%]
...............................                                          [ 46%]
tests\e2e\tier2_boundary_tests.py ...................................... [ 71%]
................................                                         [ 92%]
tests\e2e\tier3_pairwise_tests.py ........                               [ 97%]
tests\e2e\tier4_workload_tests.py ....                                   [100%]

============================== warnings summary ===============================
tests/e2e/tier2_boundary_tests.py::test_f13_boundary_malformed_json_body_webhook
  D:\miniconda3\Lib\asyncio\events.py:89: DeprecationWarning: 'HTTP_422_UNPROCESSABLE_ENTITY' is deprecated. Use 'HTTP_422_UNPROCESSABLE_CONTENT' instead.
    self._context.run(self._callback, *self._args)

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
================== 152 passed, 1 warning in 67.46s (0:01:07) ==================
```
