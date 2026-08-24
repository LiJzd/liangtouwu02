# Project: PigBot DeepSeek Harness (DSH) Architecture Refactoring

## Architecture

本项目确立“**DSH 管智能体决策与状态机，LangGraph 管确定性业务工作流与数值算法，Spring Boot 管多租户安全与业务事务**”的三层解耦架构：

```
+-----------------------------------------------------------------------------------+
|                           Frontend Layer (Vue 3 / Mobile)                         |
|  - PigBot.vue (Chat UI, Thinking Chain SSE Drawer, ECharts Curve, Data Cards)    |
+------------------------------------------+----------------------------------------+
                                           | HTTP / SSE Stream
+------------------------------------------v----------------------------------------+
|                                API / Gateway Layer                                |
|  - FastAPI (X-User-ID / Tenant Security Context Injection, A/B Routing Controller)|
+------------------------------------------+----------------------------------------+
                                           |
+------------------------------------------v----------------------------------------+
|                         DSH Core Runtime (pigbot-dsh)                             |
|  - Agent Loop (10-State Deterministic FSM, ReAct Iteration Loop)                 |
|  - Tool Registry & MCP Protocol Adapter (Draft-07 Schemas, L0/L1/L2/L3 Risk Tiers)|
|  - Immutable Session Event Log & State Recovery Engine (active_pig_id / pen_id)   |
|  - Hierarchical Trace Telemetry (Step / Tool / Workflow / Approval / Result)      |
+---------------------+-------------------------------+-----------------------------+
                      |                               |
        (Deterministic Workflows)           (Atomic Tools / APIs)
                      |                               |
+---------------------v-----------------+  +----------v-----------------------------+
|    LangGraph Deterministic Workflows  |  |    Spring Boot Business & IoT Services |
|  - Disease Analysis Workflow          |  |  - AiToolController (Pig/Farm/Alerts)  |
|  - Growth Prediction (Gompertz/DTW)   |  |  - AiToolAuthInterceptor (X-User-ID)   |
|  - Daily Briefing Workflow            |  |  - IoT Hard Gate (Approval Ticket/HMAC)|
|  - Liangtouwu ChromaDB Knowledge RAG  |  |  - ESP32 Hardware Serial Controller    |
+---------------------------------------+  +----------------------------------------+
```

---

## Feature Inventory

| # | Feature | Description | Milestone | Source |
|---|---------|-------------|-----------|--------|
| F01 | Baseline Regression Suite | S01~S20 场景端到端与工作流基线测试固化 | M1 | R1 |
| F02 | Atomic Tool Contracts | 7 大标准 Tool (Schema, Tenant Context, Timeout, Side-effect) | M2 | R2 |
| F03 | MCP Protocol Adapter | 符合 Model Context Protocol 标准的工具适配器与注册表 | M2 | R2 |
| F04 | DSH Core FSM Agent Loop | 10 状态确定性状态机驱动的 ReAct 决策循环 | M3 | R3 |
| F05 | Session Event Log & Recovery | 不可变 JSONL 事件日志与多轮实体指代消解 (`active_pig_id`) | M3 | R3 |
| F06 | Hierarchical Trace Telemetry | 分层遥测（Thought / Action / Observation / Final Answer） | M3 | R3 |
| F07 | LangGraph Workflow DSH Tools | 疾病分析、生长预测、每日简报作为 DSH 原子工具调用 | M4 | R4 |
| F08 | Mathematical Integrity Protection | Gompertz / DTW 算法数值轨与认知轨物理隔离，杜绝大模型篡改 | M4 | R4 |
| F09 | Multi-Tenant Zero-Trust Context | 网关安全上下文注入，严禁模型篡改 `tenant_id` / `user_id` | M5 | R5 |
| F10 | Cross-Tenant Security Blocking | 跨租户数据访问与非法越权操作 100% 物理阻断 (Case S13) | M5 | R5 |
| F11 | IoT High-Risk Approval Hard Gate | IoT 设备控制 (L3) 触发 ApprovalTicket 挂起与 HMAC 验签门禁 | M5 | R5 |
| F12 | Frontend SSE Protocol Adapter | `PigBot.vue` 兼容的流式输出与思维链可视化面板适配 | M6 | R6 |
| F13 | Multi-Channel Gateway Router | Web / QQ / API 多渠道统一请求归一化接入 | M6 | R6 |
| F14 | A/B Routing & Sunset Gateway | `X-PigBot-Engine` 动态灰度放量与旧版 Social Gateway 安全退役 | M6 | R6 |
| F15 | E2E 4-Tier Test Suite | Tier 1 (功能), Tier 2 (边界), Tier 3 (组合), Tier 4 (综合业务) | E2E Track | R1~R6 |
| F16 | Adversarial Hardening (Tier 5) | 白盒代码路径穿透与对抗性压力验证 | M7 | Final |

---

## Milestones

| # | Name | Scope | Dependencies | Status |
|---|------|-------|-------------|--------|
| E2E | E2E Testing Suite | 独立研发 4-Tier 场景与端到端测试套件，发布 `TEST_READY.md` | Survey | DONE |
| M1 | Baseline Regression Suite | 固化现有系统功能与 S01~S20 场景的自动化回归基准 (36+ tests) | Survey | DONE |
| M2 | Atomic Tool Contracts & MCP | 定义标准 Tool Schemas、参数校验、超时重试与 MCP 协议适配 | M1 | DONE |
| M3 | PigBot DSH Core Runtime | 实现 DSH Agent Loop FSM、Session Event Log 状态恢复与 Trace 遥测 | M2 | IN_PROGRESS |
| M4 | LangGraph Workflow & Math Guard | 接入确定性工作流，建立 Gompertz/DTW 数值隔离与防幻觉硬门禁 | M3 | PLANNED |
| M5 | Multi-Tenant Security & IoT Gate | 实现租户上下文注入、Case S13 跨租户拦截与 IoT 审批硬门禁 | M3, M4 | PLANNED |
| M6 | Frontend Adapter & Sunset | 适配 `PigBot.vue` SSE 协议，实现 A/B 灰度路由并平滑下线旧 Gateway | M4, M5 | PLANNED |
| M7 | Final 100% E2E Pass & Tier 5 Hardening | 验证 100% 通过 4-Tier 测试集，开展 Tier 5 对抗性覆盖加固 | E2E, M1~M6 | PLANNED |

---

## Interface Contracts

### 1. DSH Agent Loop <-> Tool Registry / MCP
- **Tool Protocol**: Pydantic BaseModel + JSON Schema (Draft-07).
- **Execution Signature**: `async def execute(tool_name: str, arguments: dict, context: SecurityContext) -> ToolResult`.
- **Tool Result Contract**:
  ```python
  class ToolResult(BaseModel):
      success: bool
      data: Any
      error_message: Optional[str] = None
      execution_time_ms: float
      trace_events: List[Dict[str, Any]] = Field(default_factory=list)
      requires_approval: bool = False
      approval_ticket: Optional[Dict[str, Any]] = None
  ```

### 2. DSH Engine <-> SSE Stream & Frontend `PigBot.vue`
- **SSE Stream Protocol**:
  - `event: thought` -> payload: `{"step": int, "content": str, "timestamp": str}`
  - `event: action` -> payload: `{"tool": str, "input": dict, "risk_level": str}`
  - `event: observation` -> payload: `{"tool": str, "output": Any, "status": "success"|"error"}`
  - `event: approval_required` -> payload: `{"ticket_id": str, "action": str, "params": dict, "expires_at": str}`
  - `event: final_answer_chunk` -> payload: `{"delta": str}`
  - `event: final_answer` -> payload: `{"content": str, "cards": list, "curve_data": dict, "trace_id": str}`

### 3. IoT Approval Hard Gate Contract
- **High Risk Action**: `control_iot_device` (Fan, Water Valve, Air Conditioning, Feeder).
- **Flow**:
  1. DSH detects L3 operation -> Transitions to `APPROVAL_SUSPENDED`.
  2. Generates `ApprovalTicket` (ID, TTL: 300s, HMAC signature, details).
  3. Frontend renders Approval Card for User Confirmation.
  4. User approves -> Backend issues `ApprovalReceipt` (verified by DSH via Secret Key).
  5. DSH validates receipt -> Executes `iot_controller.py` serial dispatch.

---

## Code Layout

```
ai-service/
├── pigbot-dsh/                      # [NEW] DSH Core Runtime & Harness
│   ├── __init__.py
│   ├── runtime/                     # Agent Loop, FSM, Dispatcher
│   │   ├── __init__.py
│   │   ├── agent_loop.py
│   │   ├── fsm.py
│   │   └── context.py
│   ├── tools/                       # Standard Atomic Tools & MCP Adapter
│   │   ├── __init__.py
│   │   ├── contracts.py             # Tool Contracts & JSON Schemas
│   │   ├── registry.py              # Tool Registry
│   │   ├── mcp_adapter.py           # Model Context Protocol Adapter
│   │   └── definitions/             # Atomic tool implementations
│   │       ├── pig_tools.py
│   │       ├── env_tools.py
│   │       ├── knowledge_tools.py
│   │       ├── workflow_tools.py
│   │       └── iot_tools.py
│   ├── session/                     # Session Event Log & Recovery
│   │   ├── __init__.py
│   │   ├── event_log.py             # Immutable JSONL Event Store
│   │   └── state_recovery.py        # Entity Anaphora & active_pig_id Resolver
│   ├── security/                    # Multi-tenant & IoT Hard Gates
│   │   ├── __init__.py
│   │   ├── tenant_context.py        # ContextVar & Header Injection
│   │   ├── rbac.py                  # Permission Matrix & Interceptors
│   │   └── approval_gate.py         # IoT L3 ApprovalTicket / Receipt Hard Gate
│   ├── telemetry/                   # Trace & Metrics
│   │   ├── __init__.py
│   │   └── trace.py                 # Hierarchical Tracer & SSE Broadcaster
│   ├── adapters/                    # Channel & Frontend Adapters
│   │   ├── __init__.py
│   │   ├── sse_adapter.py           # PigBot.vue SSE Event Protocol
│   │   └── router.py                # A/B Routing (dsh vs legacy)
│   └── tests/                       # DSH Runtime & Component Unit Tests
│       ├── test_agent_loop.py
│       ├── test_tool_contracts.py
│       ├── test_session_recovery.py
│       ├── test_tenant_security.py
│       └── test_iot_approval_gate.py
├── v1/logic/                        # Retained Deterministic LangGraph Workflows
│   ├── disease_analysis_workflow.py
│   ├── growth_prediction_workflow.py
│   ├── daily_briefing_workflow.py
│   └── iot_controller.py
├── pig_rag/                         # Retained RAG & Math Engines
│   ├── liangtouwu_knowledge_rag.py
│   └── math_engine/
│       ├── curve_fitter.py          # Gompertz Curve Fitter
│       └── dtw_matcher.py           # Fast-DTW Sequence Matcher
└── tests/                           # E2E & Integration Test Suites
    ├── e2e/                         # E2E 4-Tier Test Runner & Suites
    │   ├── runner.py
    │   ├── tier1_feature_tests.py
    │   ├── tier2_boundary_tests.py
    │   ├── tier3_pairwise_tests.py
    │   └── tier4_workload_tests.py
    └── ...
```
