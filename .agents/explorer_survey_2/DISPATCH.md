## 2026-08-22T06:55:40Z
Investigating the requirements and tool contracts for the PigBot DeepSeek Harness (DSH) Architecture Refactoring project.

# Working Directory
`c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\.agents\explorer_survey_2`

# Instructions
1. Read `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\.agents\ORIGINAL_REQUEST.md`.
2. Inspect existing codebase, documentation (`docs/`, `resources/`, `ai-service/`), and data models to extract exact specifications for:
   - Scenario Baseline: Enumerate and define S01~S20 core scenarios across all business categories (knowledge QA, single pig snapshot, farm environment, disease analysis, growth prediction Gompertz/DTW, farm inspection, daily briefing, multi-turn entity anaphora/state restoration, cross-tenant security blocking, high-risk IoT approval flow, fallback/error handling).
   - Atomic Tool Contracts: Define formal JSON Schemas and execution contracts for all 7 standard tools:
     1. `get_single_pig_snapshot`
     2. `query_today_environment`
     3. `query_liangtouwu_knowledge`
     4. `analyze_pig_disease`
     5. `predict_pig_growth`
     6. `run_farm_inspection`
     7. `generate_daily_briefing`
   - Strict constraints on non-hallucination for Gompertz & DTW mathematical outputs.
3. Write your detailed specification document to `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\.agents\explorer_survey_2\survey_specs_contracts.md` and write `handoff.md` in your working directory.
4. Notify orchestrator via send_message when complete.
