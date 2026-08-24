# 🐖 PigBot DeepSeek Harness (DSH) 测试基础设施架构规范 (TEST_INFRA)

## 1. 测试体系设计哲学 (Testing Philosophy)

PigBot 在从 `Social Gateway + 单体 LangGraph` 向 **DeepSeek Harness (DSH)** 架构重构过程中，确立了“**DSH 管智能体，LangGraph 管业务工作流，Spring Boot 管业务安全**”的三层解耦架构。测试体系遵循以下核心原则：

1. **真实契约验证 (Opaque-Box & Contract Integrity)**：测试坚决杜绝作弊与假断言（如 `assert True`）。所有测试严格检验 HTTP 响应状态码、JSON Schema 强校验、安全拦截边界、状态机跃迁契约与不可篡改数学不变量。
2. **渐进式可测试性 (Progressive Testability)**：测试套件既能验证现有 FastAPI 网关、工作流与数学引擎，又能无缝承接 `pigbot-dsh` 重构后的 FSM 状态机、MCP 适配器、Session Event Log 与分层 Trace 遥测。
3. **隔离与密封性 (Hermetic & Deterministic Testing)**：利用 Pytest Fixture、FastAPI TestClient/httpx 与受控 Mock 桩，消除对公网真实 DeepSeek API Key 及物理 ESP32 COM11 硬件串口的不可控依赖，保障毫秒级执行与 100% 可重复性。
4. **认知轨与数值轨物理隔离保护 (Dual-Track Math Guard)**：严格验证生物数学模型（Gompertz 生长方程与 Fast-DTW 匹配）的确定性数值输出，确保 LLM 仅负责农户友好解释，其认知修正被严格限幅在 $[-10\%, +10\%]$。

---

## 2. 特性清单与测试映射矩阵 (Feature Inventory: F01 ~ F14)

| 特性编号 | 特性名称 (Feature) | 核心职责与接口契约 | Tier 1 功能用例数 | Tier 2 边界用例数 | Tier 3 组合用例 | Tier 4 场景用例 |
|:---|:---|:---|:---:|:---:|:---:|:---:|
| **F01** | 基线回归场景集 (Baseline S01~S20) | 验证 S01~S20 涵盖知识问答、单猪画像、环控、疾病、生长预测等核心业务 | ≥5 | ≥5 | P1, P3 | W1, W2, W4 |
| **F02** | 原子工具强契约 (Tool Contracts) | 7 大标准 Tool JSON Schema 规范 (L0~L3 风险分级, 输入输出校验) | ≥5 | ≥5 | P6 | W1, W3 |
| **F03** | MCP 协议适配器 (MCP Adapter) | Model Context Protocol 工具注册、元数据导出、熔断控制与调用调度 | ≥5 | ≥5 | P4, P6 | W1, W3 |
| **F04** | DSH 核心状态机循环 (FSM Agent Loop) | 10 状态确定性 FSM 状态转移 (IDLE -> CONTEXT_INIT -> THINKING -> ...) | ≥5 | ≥5 | P4 | W2, W3 |
| **F05** | 不可变事件日志与恢复 (Session Event Log) | JSONL 事件存储、多轮对话实体指代消解 (`active_pig_id`, `active_pen_id`) | ≥5 | ≥5 | P1, P3, P8 | W4 |
| **F06** | 分层 Trace 遥测体系 (Trace Telemetry) | 树状分层遥测 (Thought, Action, Observation, Synthesis, Approval) | ≥5 | ≥5 | P4 | W2, W4 |
| **F07** | LangGraph 确定性工作流工具 (Workflow Tools) | 疾病诊断、生长预测、每日简报、现场巡检工作流包装调度 | ≥5 | ≥5 | P3, P4 | W1, W2, W4 |
| **F08** | 数学引擎防篡改保护 (Math Guard) | Gompertz 参数限幅 $A \in [80, 200]$、DTW 匹配、规则限幅 $\pm 10\%$ | ≥5 | ≥5 | P1, P7 | W4 |
| **F09** | 多租户零信任上下文 (Tenant Context) | 网关 `X-User-ID` / `X-Tenant-ID` 强制注入与防篡改 | ≥5 | ≥5 | P5 | W1, W3 |
| **F10** | 跨租户物理阻断拦截 (Cross-Tenant Guard) | Case S13 跨租户数据隔离、非法越权 401/403 物理阻断拦截率 100% | ≥5 | ≥5 | P2 | W3 |
| **F11** | 物联网高危审批硬门禁 (IoT Approval Gate) | L3 硬件操作 ApprovalTicket 挂起、TTL 300s、HMAC-SHA256 签名回执 | ≥5 | ≥5 | P2, P8 | W3 |
| **F12** | 前端 SSE 协议适配器 (SSE Adapter) | `PigBot.vue` 兼容的流式输出 (thought, action, observation, final_answer) | ≥5 | ≥5 | P5, P7 | W2, W4 |
| **F13** | 多渠道统一网关路由 (Multi-Channel Ingress) | Web, QQ, API 统一归一化为 `UnifiedIncomingMessage` | ≥5 | ≥5 | P5 | W1 |
| **F14** | A/B 灰度放量与平滑退役 (A/B Routing) | `X-PigBot-Engine` 动态灰度路由 (dsh vs legacy) 与故障平滑降级 | ≥5 | ≥5 | P6 | W1 |

---

## 3. 4-Tier 测试分层架构方法论 (4-Tier Test Suite Architecture)

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                          PigBot E2E 4-Tier 测试套件分层架构                            │
├────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                        │
│  【Tier 4: 综合业务工作流场景】 (Real-World Workloads)                                 │
│   - W1: 猪场清晨巡检与全场日报闭环 (Farm Daily Routine & Persistent Briefing)          │
│   - W2: 疑似高危疫病紧急问诊与安全隔离 (Disease Outbreak Emergency & Safety Guard)     │
│   - W3: 多栏舍氨气超标联动排风与 IoT 审批 (Multi-Pen Climate & IoT Approval Flow)      │
│   - W4: 单猪全生命周期画像与生长拐点推演 (Single Pig Snapshot & Gompertz-DTW Forecast) │
│                               ▲                                                        │
│                               │ 组合与端到端串联                                       │
│                               │                                                        │
│  【Tier 3: 跨特性多维交互测试】 (Cross-Feature Pairwise Interactions)                  │
│   - P1: 会话状态恢复 + Gompertz 数学生长推演 (F05 + F08)                               │
│   - P2: 跨租户物理隔离 + IoT 硬件审批硬门禁 (F10 + F11)                                │
│   - P3: 多轮问答 + RAG 知识检索 + 实体指代消解 (F01 + F05 + F07)                       │
│   - P4: FSM 状态机循环 + MCP 工具注册 + 分层 Trace 遥测 (F04 + F03 + F06)              │
│   - P5: 多渠道路由 + 零信任租户注入 + SSE 流式分发 (F13 + F09 + F12)                   │
│   - P6: A/B 灰度路由 + 原子工具契约 + 强类型校验 (F14 + F02 + F03)                     │
│   - P7: 规则限幅校准 + ECharts 前端曲线数据载荷 (F08 + F12)                            │
│   - P8: 会话不可变日志重放 + 待审批工单恢复与决议 (F05 + F11)                          │
│                               ▲                                                        │
│                               │ 边界与异常穿透                                         │
│                               │                                                        │
│  【Tier 2: 边界值与极端异常测试】 (Boundary, Edge Cases & Error Cascading)              │
│   - 覆盖 F01~F14：每特性 ≥5 个边界用例 (空载荷/超长注入/格式畸变/越权/超时/方程溢出)  │
│   - Gompertz 极限参数 $A \in [80, 200]$, $b \in [1, 10]$, $c \in [0.005, 0.025]$      │
│   - 租户 Header 缺失 401 拦截、跨租户越权 403 阻断、审批工单 300s TTL 超时与 HMAC 防篡改│
│                               ▲                                                        │
│                               │ 契约与单特性基础                                       │
│                               │                                                        │
│  【Tier 1: 核心功能与契约测试】 (Feature Coverage & Strict Contract Adherence)         │
│   - 覆盖 F01~F14：每特性 ≥5 个功能用例 (总计 ≥70 个单特性端到端契约用例)              │
│   - 验证 Happy-Path、JSON Schema 校验、状态码、数据结构与关键字段完整性                │
│                                                                                        │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 4. 目录与测试文件布局 (Test Directory Layout)

```text
ai-service/tests/e2e/
├── __init__.py
├── conftest.py                   # 全局 E2E 测试 Fixture、Mock 桩、安全上下文与客户端
├── tier1_feature_tests.py        # Tier 1: F01 ~ F14 核心功能与契约测试 (70+ 用例)
├── tier2_boundary_tests.py       # Tier 2: F01 ~ F14 边界值与极端异常测试 (70+ 用例)
├── tier3_pairwise_tests.py       # Tier 3: 跨特性多维组合交互测试 (8+ 组合用例)
├── tier4_workload_tests.py       # Tier 4: 真实养殖业务端到端场景测试 (4 大完整工作流)
└── runner.py                     # 统一 CLI 测试执行器 (支持 Markdown/JSON 报告输出)
```

---

## 5. 质量门禁与覆盖率指标 (Quality Gates & Thresholds)

- **通过率门禁 (Pass Rate Gate)**：Tier 1 ~ Tier 4 所有测试用例执行通过率必须达到 **100%**。
- **跨租户拦截率 (Zero-Trust Security Gate)**：跨租户越权数据访问拦截率 **100%** (HTTP 401/403)。
- **硬件高危控制阻断率 (IoT Safety Gate)**：未提供合法 HMAC ApprovalReceipt 时，L3 硬件控制阻断率 **100%**。
- **数值轨防篡改门限 (Mathematical Integrity Gate)**：Gompertz 数值预测与 DTW 输出完全由 Python 数学引擎产生，认知轨调整强制限幅于 $[-10\%, +10\%]$。
