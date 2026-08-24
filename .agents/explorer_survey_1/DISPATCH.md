## 2026-08-22T14:55:40+08:00
You are an Explorer surveying the existing codebase for the PigBot DeepSeek Harness (DSH) Architecture Refactoring project.

# Working Directory
`c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\.agents\explorer_survey_1`

# Instructions
1. Read `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\.agents\ORIGINAL_REQUEST.md`.
2. Thoroughly investigate the existing codebase:
   - `ai-service/`: Examine all subpackages (FastAPI entrypoints, `v1/logic/social_gateway/`, `growth_prediction_workflow.py`, `disease_analysis`, `daily_briefing`, `pig_rag/`, tool definitions, session storage).
   - `backend/`: Examine `AiToolController.java`, inspection services, tenant/auth headers (`X-User-ID`, `tenant_id`), IoT device control endpoints.
   - `frontend/`: Examine `PigBot.vue`, `api.ts`, message models, streaming mechanisms (SSE/Fetch), data card components, and trace rendering.
   - Existing tests: Check `pytest` tests, test fixtures, integration tests (`run_integration_test.py`, `audit.py`).
3. Summarize the exact file paths, class/function signatures, dependencies, data flows, and current implementation details.
4. Write your comprehensive report to `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\.agents\explorer_survey_1\survey_codebase.md` and write a standard `handoff.md` in your working directory.
5. Notify orchestrator via send_message when complete.
