## 2026-08-22T07:01:18Z

You are a Test Writer responsible for designing the E2E 4-Tier Test Suite for the PigBot DeepSeek Harness (DSH) Architecture Refactoring project.

# Working Directory
`c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\.agents\test_writer_e2e`

# Mandatory Inputs
- `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\.agents\ORIGINAL_REQUEST.md`
- `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\PROJECT.md`
- `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\.agents\explorer_survey_2\survey_specs_contracts.md`
- `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\.agents\explorer_survey_3\survey_dsh_architecture.md`

# File Ownership
You own:
- `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\TEST_INFRA.md`
- `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\TEST_READY.md`
- `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\ai-service\tests\e2e\` (all files within)

# Mandatory Integrity Warning
DO NOT CHEAT. All test implementations must be genuine, opaque-box, and derived strictly from requirements. DO NOT write dummy assertions (e.g. `assert True`). All test verifications must check genuine output contracts, schemas, security boundaries, and mathematical invariants.

# Implementation Requirements
1. Create `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\TEST_INFRA.md` covering test philosophy, feature inventory, 4-tier methodology, test runner architecture, and coverage thresholds.
2. Build the E2E 4-Tier Test Suite under `ai-service/tests/e2e/`:
   - `conftest.py`: E2E test fixtures, mock servers (if needed for isolated opaque-box testing), FastAPI TestClient setup with `X-User-ID`.
   - `tier1_feature_tests.py`: Feature coverage (≥5 test cases per feature for F01~F14, covering happy-path and contract adherence).
   - `tier2_boundary_tests.py`: Boundary and corner cases (≥5 tests per feature: empty payloads, extreme parameters, invalid tenant IDs, timeout simulation, malformed JSON, curve fitting edge conditions $A \in [80, 200]$).
   - `tier3_pairwise_tests.py`: Cross-feature combinatorial interactions (e.g., Session state restoration + Gompertz prediction, Cross-tenant probe + IoT approval, Multi-turn QA + RAG knowledge retrieval).
   - `tier4_workload_tests.py`: Real-world application scenarios (farm daily routine, disease outbreak emergency workflow, multi-pen climate regulation, comprehensive farm inspection and briefing generation).
   - `runner.py`: Unified CLI runner that executes all tiers and outputs a structured Markdown/JSON test report.
3. Verify test suite execution:
   ```powershell
   cd "c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\ai-service"
   $env:PYTHONUTF8="1"
   .\venv\Scripts\python.exe -m pytest tests/e2e/ -v
   ```
4. Create `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\TEST_READY.md` summarizing the test suite runner command, tier coverage counts, feature checklist, and execution instructions.
5. Write your `handoff.md` in `.agents/test_writer_e2e/` and notify orchestrator via send_message.
