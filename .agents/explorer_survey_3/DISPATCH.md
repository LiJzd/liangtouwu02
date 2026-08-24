## 2026-08-22T06:55:40Z
<USER_REQUEST>
You are an Explorer surveying the DSH Runtime, Security Hard Gates, and Frontend Integration Architecture for the PigBot DeepSeek Harness (DSH) Architecture Refactoring project.

# Working Directory
`c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\.agents\explorer_survey_3`

# Instructions
1. Read `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\.agents\ORIGINAL_REQUEST.md`.
2. Investigate and design the technical blueprint for:
   - DSH Core Runtime Architecture (`pigbot-dsh` layout: profile, plugins, tools, prompts, policies, adapters, tests): Agent Loop state machine, Tool Registry / MCP adapter, Session Event Log format & state recovery, hierarchical Trace telemetry.
   - Multi-tenant Isolation & RBAC: Gateway security context injection (`tenant_id`, `user_id`), validation decorators, zero-trust parameter verification.
   - High-Risk IoT Operation Hard Gate: Approval Required state, suspension/resume mechanism, verification receipt with Spring Boot backend.
   - Frontend Adapter & Sunset: Compatibility layer for `PigBot.vue`, multi-channel support (Web/QQ), SSE/streaming trace event protocol, A/B gray-release & sunset path for old Social Gateway.
3. Write your blueprint report to `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\.agents\explorer_survey_3\survey_dsh_architecture.md` and write `handoff.md` in your working directory.
4. Notify orchestrator via send_message when complete.
</USER_REQUEST>
