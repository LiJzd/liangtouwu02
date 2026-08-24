# 5-Component Handoff Report

**Agent**: Explorer (Codebase Survey)  
**Working Directory**: `c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\.agents\explorer_survey_1`  
**Target File**: `survey_codebase.md`  
**Date**: 2026-08-22  

---

## 1. Observation

1. **AI 服务核心路由与入口**:
   - `ai-service/main.py` lines 169-183: 全局中间件 `check_x_user_id` 拦截所有请求，强制校验 `x-user-id` 请求头，缺失时返回 401:
     ```python
     x_user_id = request.headers.get("x-user-id")
     if not x_user_id:
         return JSONResponse(status_code=status.HTTP_401_UNAUTHORIZED, content={"code": 401, "message": "Missing X-User-ID header", ...})
     ```
   - `ai-service/main.py` lines 260-267: 挂载 `Social Gateway` 控制器路由于 `/api/v1/gateway`。
   - `ai-service/v1/logic/social_gateway/controller.py` lines 28-33: 提供统一的 `POST /api/v1/gateway/handle` 端点，支持 JSON Payload 与多模态 Multipart/Form-data。
   - `ai-service/v1/logic/social_gateway/graph.py` lines 41-79: 7节点状态图编排 (`resolve -> planner -> validator -> permission -> executor -> aggregate -> audit`)。

2. **确定性业务工作流与算法引擎**:
   - `ai-service/v1/logic/growth_prediction_workflow.py` lines 137-162 & 225-260: 数值轨使用 Gompertz 生长模型 $W(t)=A \cdot e^{-b \cdot e^{-c \cdot t}}$ 拟合，认知轨输出调整系数并通过 `bounded_curve_calibration_node` 进行 $[-10\%, +10\%]$ 规则限幅和高风险标记。
   - `ai-service/v1/logic/disease_analysis_workflow.py` lines 58-66 & 208-228: 兽医健康分析状态图，使用 `AIAnalysisOutput` Pydantic 强类型约束，并在 `medical_safety_guard_node` 过滤绝对化断言，高风险自动标记人工审核。
   - `ai-service/v1/logic/daily_briefing_workflow.py` lines 133-167 & 221-236: 基于规则引擎检测环境与告警异常，调用 LLM 撰写日报并通过一致性守卫拦截数据幻觉。
   - `ai-service/pig_rag/liangtouwu_knowledge_rag.py` lines 47-208: 本地 ChromaDB 向量库，包含 20 个金华两头乌专属知识切片（涵盖 Gompertz 拐点 141 日龄/48.0kg、DB3307 限饲规范、气喘病净化方案等）。
   - `ai-service/pig_rag/math_engine/curve_fitter.py` & `dtw_matcher.py`: 提供客观数值拟合及带 Sakoe-Chiba 窗限的 Fast-DTW 序列比对。

3. **Java 后端接口与鉴权拦截**:
   - `backend/liangtouwu-business/src/main/java/com/liangtouwu/business/interceptor/AiToolAuthInterceptor.java` lines 24-37: 拦截器强制检查 `X-User-ID` Header，缺失时拦截并返回 HTTP 401。
   - `backend/liangtouwu-business/src/main/java/com/liangtouwu/business/controller/AiToolController.java` lines 36-83: 提供 `POST /v1/ai-tool/pigs/list`、`/pigs/info`、`/pigs/abnormal`、`/farm/stats`、`/alerts/publish` 五大接口。
   - `backend/liangtouwu-business/src/main/java/com/liangtouwu/business/controller/AlertController.java` lines 52-55: 提供 `GET /alerts/stream` (SSE) 供前端实时接收预警。

4. **前端交互与思维链 Trace 渲染**:
   - `frontend/src/api.ts` lines 794-850: `chatWithPigBot` 方法向 `/api/v1/gateway/handle` 发送请求，携带 `X-User-ID` 请求头与 `trace_id` 元数据。
   - `frontend/src/api.ts` lines 876-903: `streamAgentTrace` 订阅 `/api/v1/agent/debug/agent-trace` SSE 事件流。
   - `frontend/src/pages/PigBot.vue` lines 208-288: 监听 SSE 事件 (`thought`, `action`, `observation`, `final_answer`, `final_answer_chunk`)，右侧面板渲染多智能体决策步骤，聊天气泡打字机式流式更新。

5. **现有自动化测试与基线通过率**:
   - 执行命令 `$env:PYTHONUTF8="1"; .\venv\Scripts\python.exe -m pytest tests/ v1/tests/`，实测结果：**36 passed in 33.99s (通过率 100%)**。

---

## 2. Logic Chain

1. **从 Observation 1 & 2 到 结论 A（业务确定性工作流完备）**：
   - 现有的 `growth_prediction_workflow.py`、`disease_analysis_workflow.py`、`daily_briefing_workflow.py` 以及 RAG 知识库具备严密的算法限幅、安全守卫与测试覆盖（36 个测试全部通过）。
   - 因此，在 DSH 重构中，这些确定性 LangGraph 工作流应被完整保留为原子能力（Tool），无需重写底层数学逻辑。

2. **从 Observation 1 & 3 到 结论 B（调度层与工具契约亟需解耦）**：
   - 当前 `social_gateway` 采用静态 7 节点单轮规划，且工具函数集中在 `bot_tools.py` 中，缺乏对复杂多轮状态（如 `active_pig_id`）的持久化管理与标准 MCP / Tool Contract 封装。
   - 且 IoT 设备控制目前在 `bot_tools.py` 与 `iot_controller.py` 中可直接执行，未配置人工确认（Approval Required）硬门禁。
   - 因此，必须构建独立 `pigbot-dsh` 模块，规范化定义 Tool Contract，确立“DSH 管智能体决策，LangGraph 管确定性工作流，Spring Boot 管业务安全”的分层架构。

3. **从 Observation 1, 3, 4 到 结论 C（多租户与前端无感兼容性保障）**：
   - 后端 `AiToolAuthInterceptor` 和 AI 中间件 `check_x_user_id` 均以 `X-User-ID` 为鉴权标识；前端 `PigBot.vue` 依赖固定 SSE 协议字段。
   - 因此，DSH 重构必须保证 `tenant_id`/`user_id` 从网关上下文注入（杜绝模型篡改），并保持 API 接口与 SSE 事件协议向前兼容，实现前端零感知平滑升级。

---

## 3. Caveats

1. **硬件环境**：当前测试运行在本地模拟模式下，真实的 ESP32 串口硬件设备 (`COM11`) 和海康威视 RTSP 摄像头在未物理连接时会自动降级走 Mock 逻辑。
2. **多租户数据源**：当前数据库中主要依赖 `bot_users` 与 demo 用户，生产环境下需对接企业级租户体系。

---

## 4. Conclusion

- 代码库全景调研完毕，已生成完整的架构分析与场景映射报告：[`survey_codebase.md`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/.agents/explorer_survey_1/survey_codebase.md)。
- 明确了 DSH 重构的技术边界：
  1. 保护现有确定性工作流与 RAG 向量库（保留纯数值计算与科学诊断规则）。
  2. 解耦业务能力为 8 个标准 Tool Contract，并纳入 `pigbot-dsh` 独立调度体系。
  3. 建立多租户跨越拦截与高风险 IoT 审批硬门禁（Hard Gates）。
  4. 保持前端 `PigBot.vue` 与 API 契约平滑兼容。

---

## 5. Verification Method

1. **独立复现测试命令**：
   ```powershell
   cd "c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\ai-service"
   $env:PYTHONUTF8="1"
   .\venv\Scripts\python.exe -m pytest tests/ v1/tests/ -v
   ```
   **预期结果**：36 项测试全部通过（36 passed）。

2. **产出报告查验**：
   - 查看报告文件：`.agents/explorer_survey_1/survey_codebase.md`
   - 验证报告内容覆盖了四大部分：AI 服务结构、Java 后端、Vue 前端以及 S01~S20 场景映射矩阵。
