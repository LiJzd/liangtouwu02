# 🤝 探索交接报告 (HANDOFF.md) — explorer_survey_3

## 1. 观察结果 (Observation)

通过对项目各端（前端 `frontend/`、后端 `backend/`、AI 算力层 `ai-service/`、数据库 `database/` 及文档 `docs/`）代码库的深度检视，得到以下核心事实：

1. **现有 Social Gateway 实现模式**：
   - 位于 [`ai-service/v1/logic/social_gateway/`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/ai-service/v1/logic/social_gateway/)。
   - `graph.py:41-79` 使用了 7 节点的 LangGraph 状态图（`resolve -> planner -> validator -> permission -> executor -> aggregate -> audit`）。
   - `planner.py:88-125` 调用 DashScope LLM 生成单次静态 `ExecutionPlan`，缺乏动态 ReAct 状态循环与跨轮次会话状态恢复能力。
   - `registry.py:128-163` 注册了 7 个基础包装器（如 `get_single_pig_snapshot`, `run_disease_analysis`, `run_growth_prediction` 等）。

2. **前端与 SSE 交互契约**：
   - 前端 [`frontend/src/pages/PigBot.vue:214-288`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/PigBot.vue) 和 [`frontend/src/api.ts:879-903`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/api.ts) 通过 `/api/v1/agent/debug/agent-trace?client_id=...` 监听 SSE 消息。
   - 前端支持的事件类型包括 `thought`、`action`、`observation`、`final_answer`、`final_answer_chunk`、`connected`、`error`、`heartbeat`。
   - 聊天接口调用 [`frontend/src/api.ts:794-850`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/api.ts) 向 `/api/v1/gateway/handle` 发送请求，携带 `X-User-ID`。

3. **后端安全与多租户隔离机制**：
   - Spring Boot 端 [`backend/liangtouwu-business/src/main/java/com/liangtouwu/business/interceptor/AiToolAuthInterceptor.java:24-44`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/backend/liangtouwu-business/src/main/java/com/liangtouwu/business/interceptor/AiToolAuthInterceptor.java) 强制拦截 `/v1/ai-tool/**`，校验 `X-User-ID` Header。
   - FastAPI 端 [`ai-service/main.py:169-183`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/ai-service/main.py) 同样挂载了全局中间件检查 `X-User-ID`。

4. **IoT 与硬件控制现状**：
   - [`ai-service/v1/logic/iot_controller.py:53-132`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/ai-service/v1/logic/iot_controller.py) 通过 `serial.Serial(SERIAL_PORT="COM11", 115200)` 向 ESP32 发送单字符 `'1'`（开）、`'0'`（关）、`'s'`（查）。
   - 当前缺少物理审批门禁机制（Approval Hard Gate），高风险硬件操作容易被直接调用。

---

## 2. 逻辑链条 (Logic Chain)

1. **解耦必要性（由 Observation 1 支持）**：
   - 现有的 Social Gateway 将“会话意图规划”与“确定性算法执行”紧密耦合在单个 LangGraph 图中，导致多轮实体指代（如前一轮问“3号舍5号猪”，后一轮问“它能长多重”）容易丢失。
   - 重构为 DSH 之后，由 DSH 核心运行时掌管 Agent Loop 状态机与 Session Event Log（不可变事件流），而业务算法（Gompertz/DTW）保留在 LangGraph 工作流中，实现“DSH 管智能体，LangGraph 管业务工作流”。

2. **多租户与 RBAC 零信任（由 Observation 3 支持）**：
   - 必须通过网关上下文注入（`Security Context Injection`），将 `tenant_id` 与 `user_id` 从 Header 绑定到运行时 ContextVar 中，杜绝大模型在 Prompt 内伪造租户 ID。
   - 在 Tool 执行层挂载 `@require_tenant_context` 和 `@rbac_permission_guard`，跨租户查询（Case S13）由 Spring Boot 拦截器与数据库行级过滤直接阻断。

3. **高风险 IoT 硬门禁设计（由 Observation 4 支持）**：
   - 将 IoT 设备控制划分为 L3 级高风险操作，触发 `APPROVAL_SUSPENDED` 状态，生成具有 300s TTL 的 `ApprovalTicket`。
   - 农户在前端确认后，由 Spring Boot 生成加密 HMAC `ApprovalReceipt`，DSH 验签通过后才调用 `iot_controller.py` 向串口下发物理指令，确保人机在环（Human-in-the-loop）安全性。

4. **前端零感知平滑过渡（由 Observation 2 支持）**：
   - DSH 适配器完全匹配 `PigBot.vue` 的 `thought/action/observation/final_answer_chunk` 等 8 类 SSE 事件格式。
   - 通过 A/B 动态网关路由（`X-PigBot-Engine: dsh | legacy`）实现灰度放量（10% -> 30% -> 50% -> 100%），最终安全下线旧版 Social Gateway。

---

## 3. 注意事项与假设 (Caveats)

1. **硬件串口依赖**：IoT 硬件控制在没有连接物理 ESP32 设备时，`iot_controller.py` 会自动降级为模拟模式（`simulated_state`），不影响软件与接口层面的审批门禁测试。
2. **向量数据库环境**：两头乌知识库已持久化于 `ai-service/liangtouwu_knowledge_chroma_db/`，测试时依赖 `DASHSCOPE_API_KEY` 或本地模拟 embedding。
3. **未涉及范围**：本调研聚焦于 DSH 核心运行时、安全硬门禁与前端集成架构设计，未直接修改生产源码。

---

## 4. 结论 (Conclusion)

已完成 PigBot DSH 重构的技术蓝图设计，技术方案已在 [`survey_dsh_architecture.md`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/.agents/explorer_survey_3/survey_dsh_architecture.md) 中完整输出。
方案明确了：
1. `pigbot-dsh` 的 7 模块工程布局与 10 状态 FSM 状态机；
2. 不可变 Session Event Log 格式与跨轮次实体（`active_pig_id`, `active_pen_id`）恢复引擎；
3. 零信任多租户上下文注入与 RBAC 校验装饰器；
4. L3 级 IoT 设备控制的 ApprovalTicket/ApprovalReceipt 物理审批硬门禁；
5. `PigBot.vue` 零修改 SSE 适配层与 A/B 灰度平滑下线退役路径。

---

## 5. 独立验证方法 (Verification Method)

1. **查阅设计蓝图完整性**：
   - 检查文档：[`survey_dsh_architecture.md`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/.agents/explorer_survey_3/survey_dsh_architecture.md)
   - 验证是否涵盖 DSH Core Runtime、Multi-tenant RBAC、IoT Hard Gate、Frontend Adapter & Sunset 4 大核心领域。
2. **代码基线对照查验**：
   - 对照 [`frontend/src/pages/PigBot.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/PigBot.vue) 确认 SSE 事件类型（`thought`, `action`, `observation`, `final_answer_chunk` 等）100% 兼容。
   - 对照 [`backend/liangtouwu-business/src/main/java/com/liangtouwu/business/controller/AiToolController.java`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/backend/liangtouwu-business/src/main/java/com/liangtouwu/business/controller/AiToolController.java) 确认租户 `X-User-ID` 约束对齐。
