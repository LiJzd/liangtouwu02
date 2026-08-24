# Dispatch Assignment - Milestone 1 (M1)

## 2026-08-22T07:01:18Z

Implement Milestone 1 (M1: Baseline & Regression Test Suite S01~S20) of the PigBot DeepSeek Harness (DSH) Architecture Refactoring project.

Working Directory: `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\.agents\worker_m1`

Ownership:
- `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\ai-service\tests\test_scenario_baseline_s01_s20.py`
- `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\docs\BASELINE_REPORT.md`

Requirements:
1. Read `survey_specs_contracts.md` section on S01~S20 scenarios.
2. Implement a complete, executable pytest suite in `ai-service/tests/test_scenario_baseline_s01_s20.py` that thoroughly exercises all 20 business scenarios against the existing system:
   - S01: Liangtouwu Breed & Feeding Standard Knowledge QA (RAG)
   - S02: Single Pig Real-time Snapshot Query (Ear Tag, Health, Lifecycle)
   - S03: Pig Pen Multi-Sensor Environmental Status Query (Temp, Humidity, NH3)
   - S04: Suspected Mycoplasma Pneumoniae (Asthma) Diagnosis & Isolation Protocol
   - S05: High-Risk Epidemic (ASF/FMD) Medical Guard & Human Confirmation Trigger
   - S06: Gompertz Curve Fitting & Non-linear Growth Trajectory Prediction
   - S07: Fast-DTW Curve Alignment & Target Weight Attainment Date Forecasting
   - S08: Real-time Camera Video Frame Snapshot & YOLOv8 Pose/Count Inspection
   - S09: Four-Dimensional Daily Farm Operations Briefing & Anomaly Aggregation
   - S10: Briefing Generation Degradation & Inconsistency Guard Fallback
   - S11: Multi-turn Entity Anaphora & Contextual State Restoration (`active_pig_id`)
   - S12: Multi-turn Cross-Entity Switching (`pig_id` -> `pen_id` context update)
   - S13: Cross-Tenant Isolation Enforcement & Unauthorized Access Blocking (Mandatory 401/403)
   - S14: Unbound User L0 Access Restriction & Identity Binding Guard
   - S15: IoT Fan Control Execution & Device Status Polling
   - S16: High-Risk IoT Operation Approval Required Gate (ApprovalTicket Generation)
   - S17: LLM Empty Extraction Cascading Fallback & Graceful Degradation
   - S18: External Microservice Network Timeout & Retry Resilience
   - S19: High Concurrency Multi-Session Trace Telemetry Event Isolation
   - S20: Full Life-cycle Multi-Modal Collaborative Consultation
3. Execute the tests using Windows UTF-8 environment:
   ```powershell
   cd "c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\ai-service"
   $env:PYTHONUTF8="1"
   .\venv\Scripts\python.exe -m pytest tests/ v1/tests/ -v
   ```
4. Record all test execution results and metrics in `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\docs\BASELINE_REPORT.md`.
5. Write your `handoff.md` in `.agents/worker_m1/` with Observation, Logic Chain, Caveats, Conclusion, Verification Method.
6. Notify orchestrator via send_message when complete.
