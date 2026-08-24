# PigBot 基于 DeepSeek Harness (DSH) 架构重构 — 代码库全景调研与架构图谱

**项目名称**：金华两头乌智慧养殖监测系统 (掌上明猪 - PigBot)  
**调研日期**：2026-08-22  
**调研工程师**：Explorer Agent (Survey & Architecture Mapping)  
**调研版本基线**：Git Commit `7345126 refactor: consolidate ai workflows` / `6f8d45a`  

---

## 1. 调研执行摘要 (Executive Summary)

金华两头乌智慧养殖系统是一个三端异构的智能化农业物联与大模型应用系统：
1. **前端 (Frontend)**：Vue 3 + Vite + TailwindCSS + TypeScript (运行端口 `5173`)，包含生猪全景大屏、实时监控、生长曲线、预警中心、设备遥控以及 **PigBot 智能助理** 交互界面。
2. **后端 (Backend)**：Spring Boot 3 + MyBatis-Plus + MySQL (运行端口 `8080`)，提供生猪档案、场区统计、告警流推送 (SSE)、讯飞 TTS 语音合成以及专供 AI 调用的 `AiToolController` 安全接口（强制校验 `X-User-ID` 头）。
3. **AI 算力与智能体层 (AI-Service)**：FastAPI + LangGraph + ChromaDB / Milvus + 阿里云 DashScope Qwen / Text-Embedding (运行端口 `8000`)。

### 核心重构目标
将既有自研的 `Social Gateway + LangGraph Agent` 调度层，平滑升级重构为 **DeepSeek Harness (DSH)** 架构：
- **确立分层边界**：“DSH 管智能体决策与专家调度，LangGraph 管确定性业务工作流与计算管道，Spring Boot 管业务数据安全与权限”。
- **Tool Contract 规范化**：标准化解耦业务原子工具（包含单猪档案、环境查询、两头乌知识库、疾病分析、生长预测、场区巡检、每日简报、IoT 设备控制）。
- **硬门禁 (Hard Gates)**：跨租户数据隔离拦截（Case S13）与高风险操作（IoT 风机/水阀/投喂）人工审批（Approval Required）机制。
- **无感兼容**：保持前端 `PigBot.vue` 界面交互、数据卡片与 SSE Trace 思维链面板 100% 兼容。

---

## 2. 既有系统子模块深度调查

### 2.1 AI 服务 (`ai-service/`) 架构与文件拓扑

```
ai-service/
├── main.py                          # FastAPI 主入口：生命周期管理、中间件、路由挂载
├── v1/
│   ├── common/
│   │   ├── config.py                # Pydantic Settings 配置 (DashScope, MySQL, YOLO, 端口等)
│   │   ├── db.py                    # SQLAlchemy 异步引擎 (aiomysql)
│   │   ├── llm_client.py            # DashScopeNativeChat 客户端封装
│   │   └── langchain_compat.py      # LangChain 兼容回调基类
│   ├── objects/
│   │   ├── bot_models.py            # 数据库实体 (BotUser, BotSubscription, BotOutbox, BotConversation)
│   │   ├── bot_schemas.py           # Pydantic 请求响应 DTO
│   │   └── perception_dto.py        # 视觉检测相关 DTO
│   ├── logic/
│   │   ├── social_gateway/          # 当前的智能体调度网关 (LangGraph 7节点状态图)
│   │   │   ├── graph.py             # 核心 StateGraph (resolve -> planner -> validator -> permission -> executor -> aggregate -> audit)
│   │   │   ├── schemas.py           # GatewayState, UnifiedIncomingMessage, ExecutionPlan 等
│   │   │   ├── planner.py           # 自然语言意图解析与工具规划器 (LLM 输出 JSON)
│   │   │   ├── resolver.py          # 用户租户绑定校验与身份解析
│   │   │   ├── validator.py         # 工具白名单与必填参数校验
│   │   │   ├── permission.py        # RBAC 权限等级过滤 (L0~L3)
│   │   │   ├── executor.py          # 计划步骤顺序执行器
│   │   │   ├── aggregator.py        # 结果聚合与回复拼装
│   │   │   ├── audit.py             # 审计日志生成
│   │   │   ├── registry.py          # 工具注册表 ToolRegistry 与工具包装器
│   │   │   ├── controller.py        # API 路由: POST /api/v1/gateway/handle
│   │   │   └── adapters/
│   │   │       ├── base.py          # ChannelAdapter 抽象基类
│   │   │       └── qq_adapter.py    # QQ 平台协议适配器
│   │   ├── growth_prediction_workflow.py # 生长预测确定性 LangGraph 工作流 (Gompertz + 限幅 AI 调优)
│   │   ├── disease_analysis_workflow.py  # 疾病分析确定性 LangGraph 工作流 (Pydantic 校验 + 兽医安全守卫)
│   │   ├── daily_briefing_workflow.py    # 每日简报确定性 LangGraph 工作流 (规则异常计算 + 结构化撰写)
│   │   ├── bot_tools.py             # 底层工具实现集 (通过 HTTP 调用 Java 后端 / RAG / 视觉 / IoT)
│   │   ├── bot_controller.py        # QQ Bot 消息处理与 ASR 语音转文字路由
│   │   ├── bot_scheduler.py         # 定时简报任务调度器 (轮询 BotSubscription)
│   │   ├── iot_controller.py        # ESP32 串口/模拟蓝牙设备控制器
│   │   ├── perception_controller.py # YOLOv10 视觉推理控制器与 MJPEG 视频流推流
│   │   ├── pig_inspection_controller.py # 生猪检测与简报同步/SSE流式生成接口
│   │   └── agent_debug_controller.py    # SSE 实时推理链路追踪 (/api/v1/agent/debug/agent-trace)
│   └── db/
│       ├── milvus_client.py         # Milvus Lite 向量库管理
│       ├── bm25_retriever.py        # BM25 稀疏关键词检索
│       └── hybrid_retriever.py      # RRF 融合重排与 BGE-Reranker 接口
└── pig_rag/
    ├── liangtouwu_knowledge_rag.py  # 两头乌专属知识库 RAG (20个高质量 Chunk, DashScope Embedding)
    ├── pig_lifecycle_rag.py         # 生猪全生命周期时序切片 RAG (Timeline Slicing)
    ├── pig_rag_system.py            # 生理特征向量检索 RAG
    └── math_engine/
        ├── curve_fitter.py          # Gompertz 数学拟合引擎 (非线性最小二乘法 curve_fit)
        └── dtw_matcher.py           # Fast-DTW (Sakoe-Chiba 窗限) 历史生长序列比对
```

#### 2.1.1 FastAPI 入口与中间件 (`main.py`)
- **生命周期 (Lifespan)**：启动时异步调用 `init_db()` 初始化表结构，触发 `init_liangtouwu_knowledge_db()` 构建/加载 ChromaDB，并启动 `scheduler_loop` 后台定时简报线程；关闭时安全清理事件与显存。
- **CORS 中间件**：使用 `CORSPreflightMiddleware` 拦截 OPTIONS 请求并使用 `allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?"` 允许前端跨域调用。
- **租户鉴权拦截**：`check_x_user_id` 中间件拦截所有非静态资源和接口文档请求，未携带 `x-user-id` 请求头时强制返回 401 Unauthorized。
- **全局异常处理**：捕获 `ValueError` (400) 与通用 `Exception` (500)，格式化为结构化 `ErrorResponse`。

#### 2.1.2 既有调度网关 (`social_gateway/`) 实现机制
- **状态模型 (`GatewayState`)**：包含 `message: UnifiedIncomingMessage`、`user_context: Optional[UserContext]`、`plan: Optional[ExecutionPlan]`、`validated_plan: Optional[ExecutionPlan]`、`interruption_reason: Optional[str]`、`execution_results: List[StepResult]`、`final_response: Optional[str]`、`trace_id: str`。
- **节点路由流**：
  1. `resolve` (`resolver.py`)：查询 `bot_users` 数据库，判断 `is_bound`，未绑定时设置 `interruption_reason="unbound_user"` 直接流转至 `aggregate`。
  2. `planner` (`planner.py`)：调用 DashScope LLM（提示词中包含全局可用工具描述清单），要求仅输出纯 JSON 格式的 `ExecutionPlan`。若缺少参数或意图不明，设置 `required_clarification=True`。
  3. `validator` (`validator.py`)：校验 `tool_name` 是否属于注册表白名单，校验关键参数（如 `pig_id`, `pen_id`），若有未知工具或缺失参数则安全阻断。
  4. `permission` (`permission.py`)：根据工具等级 (`L0`, `L1`, `L2`, `L3`) 校验 `user_context.role`，非 admin 执行 `L3` 操作时直接拦截并推送报错 Trace。
  5. `executor` (`executor.py`)：遍历 `validated_plan.steps`，通过 `push_debug_event` 推送 `action` / `observation` 到 SSE 队列，调用工具函数 `tool_def.func(step.args)`。
  6. `aggregate` (`aggregator.py`)：聚合工具执行结果，生成最终回复文本，通过 `push_debug_event` 推送 `final_answer`。
  7. `audit` (`audit.py`)：记录完整的操作审计日志（用户、租户、渠道、意图、步骤成功状态等）。

#### 2.1.3 三大确定性业务工作流 (LangGraph Workflows)
1. **生长预测工作流 (`growth_prediction_workflow.py`)**：
   - **双轨解耦**：数值轨采用 Gompertz 方程 $W(t) = A \cdot e^{-b \cdot e^{-c \cdot t}}$ 拟合基线曲线，认知轨输入环境上下文由大模型输出调整系数 `suggested_adjustment_ratio`。
   - **限幅规则守卫 (`bounded_curve_calibration_node`)**：置信度 `< 0.6` 时调整系数归零；超出 $[-10\%, +10\%]$ 区间时强制截断限幅；若调整强度为 `high` 则设置 `human_review_required=True` 触发人工复核警告。
2. **疾病分析工作流 (`disease_analysis_workflow.py`)**：
   - 提取猪只编号与症状 $\rightarrow$ 检索单猪档案与健康记录 $\rightarrow$ 检索环境与 RAG 猪病知识 $\rightarrow$ LLM 结构化诊断输出（严格遵循 `AIAnalysisOutput` Pydantic Schema） $\rightarrow$ 医疗安全守卫（拦截绝对性断言，替换为“疑似”，高风险强制标记人工审核） $\rightarrow$ 报告渲染。
3. **每日简报工作流 (`daily_briefing_workflow.py`)**：
   - 规则引擎计算异常项（温度偏离 15~30℃、氨气 >20ppm、未处理告警等） $\rightarrow$ 构建结构化上下文 $\rightarrow$ LLM 撰写标题/摘要/指标/建议 $\rightarrow$ 一致性守卫拦截虚假数据与空字段 $\rightarrow$ 降级模式兜底输出。

#### 2.1.4 两头乌专属知识库与数学算法引擎
- **`liangtouwu_knowledge_rag.py`**：包含 20 个切片知识（覆盖寿字头/川字头/老鼠头品系特征、繁殖性能、生长常数、Gompertz拐点参数 141日龄/48kg、DB3307限饲与粗纤维标准、气喘病净化与环境底线、JH-T2T 基因组数据集、TIRPigEar 红外测温、aSwine 咳嗽声学监测、肉质脂肪酸与挥发性成分、分娩压仔预警等），使用 DashScope `text-embedding-v3` 构建本地 Chroma 向量库。
- **`pig_lifecycle_rag.py`**：时间序列切片（Timeline Slicing），将历史生猪划分为多月观测截面，彻底杜绝大模型在预测阶段发生“时空数据穿越”。
- **`math_engine/`**：`curve_fitter.py`（基于 Scipy 的非线性最小二乘拟合与品种标准对比）、`dtw_matcher.py`（带 Sakoe-Chiba 窗限的 Fast-DTW 序列比对）。

---

### 2.2 后端微服务 (`backend/`) 架构与安全交互

- **技术栈**：Java 17 + Spring Boot 3.x + MyBatis-Plus + MySQL 8.0。
- **安全与多租户隔离**：
  - `AiToolAuthInterceptor.java`：拦截器拦截所有路径，强制验证 HTTP Header `X-User-ID`，若缺失直接返回 HTTP 401 `{"code":401,"message":"缺少 X-User-ID Header，拒绝访问"}`。
  - `AiToolController.java` (`/v1/ai-tool/**`) 专供 AI 端调用：
    - `POST /v1/ai-tool/pigs/list`：查询猪只列表（支持分页、异常过滤）。
    - `POST /v1/ai-tool/pigs/info`：获取单猪档案与全生命周期历史。
    - `POST /v1/ai-tool/pigs/abnormal`：按健康评分阈值检索异常猪只。
    - `POST /v1/ai-tool/farm/stats`：获取猪场宏观统计数据（存栏数、健康率、平均温湿度等）。
    - `POST /v1/ai-tool/alerts/publish`：向全场发布异常预警并触发 SSE 广播。
- **桥接与转发**：
  - `InspectionController.java` & `InspectionServiceImpl.java`：充当 AI 服务与前端的代理层，负责转发 `/api/v1/inspection/generate` 及流式 SSE 请求。
  - `AlertController.java`：提供 `/alerts/stream` (SSE) 供前端实时接收预警，以及 `/alerts/tts` 对接触发科大讯飞语音播报。

---

### 2.3 前端应用 (`frontend/`) 交互与组件模型

- **技术栈**：Vue 3 + Vite + TypeScript + TailwindCSS + marked + DOMPurify。
- **核心组件与页面**：
  - `PigBot.vue`：
    - **移动端模拟器 UI**：具有动态岛、头部状态、聊天消息流与底部功能栏。
    - **多模态输入**：支持文字输入、文件选择/剪贴板上传图片 (Base64)、网页录音 (Audio Blob WebM 格式)。
    - **消息模型 (`ChatMessage`)**：包含 `id`, `role ('user' | 'assistant')`, `content`, `image`, `audio`, `timestamp`, `isTyping`。
    - **实时 Trace 追踪面板 (右侧)**：通过 SSE 连接 `/api/v1/agent/debug/agent-trace?client_id={trace_id}`，接收 `thought`（思考过程）、`action`（工具调用及参数折叠面板）、`observation`（观察结果折叠面板）、`final_answer`（最终结论）及 `final_answer_chunk`（流式打字机同步更新聊天气泡）。
  - `api.ts`：
    - `chatWithPigBot(messages, imageUrls, audioBlob, metadata)`：统一向 `/api/v1/gateway/handle` 发送请求（若有音频则使用 `FormData` 编码多模态流，若为文本/图片则使用 JSON），请求头附带 `X-User-ID`。
    - `streamAgentTrace(clientId, onEvent)`：订阅 SSE 追踪流。
    - `streamPigInspectionReport` & `streamBriefing`：流式请求 AI 端接口并解析 SSE 帧。
  - **业务数据卡片页面**：
    - `GrowthCurve.vue`：ECharts 渲染历史实测曲线与预测曲线。
    - `DailyBriefing.vue`：展示每日智能诊断简报与历史归档。
    - `RemoteControl.vue`：风机、恒温空调、水阀、自动投喂机等物联设备状态控制。

---

### 2.4 测试套件与基线现状

1. **Pytest 自动化测试集** (`ai-service/tests/` & `ai-service/v1/tests/`)：
   - `test_architecture_isolation.py` (3 passed)：架构物理隔离校验（工作流中禁止直接引用旧 multi_agent_core/central_agent_core、网关定时任务审计日志、Web 请求格式）。
   - `test_social_gateway.py` (6 passed)：未绑定用户拦截、单猪查询、参数缺失追问、疾病分析、未知工具拦截、复合任务多步编排。
   - `test_growth_prediction_workflow.py` (5 passed)：正常预测、历史缺失回退、环境负面修正、越界限幅 (0.10) 与人工复核、基线异常兜底。
   - `test_disease_workflow.py` (5 passed)：正常分析、缺少猪号追问、数据库超时回退、高风险疑似转化与兽医告警、LLM 解析失败修复。
   - `test_daily_briefing_workflow.py` (5 passed)：正常简报、数据缺失简报、高优先级异常标记、数据一致性拦截、LLM 失败降级。
   - `test_farm_inspection.py` (3 passed)：工具包装器参数验证。
   - `test_growth_curve_crash_fix.py` (2 passed)：双轨报告数据构建与异常修复。
   - `test_liangtouwu_rag.py` (2 passed)：知识库向量检索与 API 接口。
   - `test_unified_gateway.py` & `test_web_uses_gateway_handle.py` (3 passed)：网关统一端点测试。
   - `test_capture_snapshot.py` & `test_cron_triggers.py` (2 passed)：视觉快照与定时触发。
   - **当前测试结果**：**36 passed in 33.99s (通过率 100%)**。

2. **集成与静态审计脚本**：
   - `run_integration_test.py`：端到端集成测试，验证前端代理与后端 `/api/v1/gateway/handle` 连通性。
   - `audit.py`：静态代码扫描与 pytest 回归执行，检测废弃旧架构残留关键字。

---

## 3. 核心对象与函数接口清单 (Signature & Interface Inventory)

### 3.1 AI 端关键接口清单

| 文件路径 | 类名 / 函数名 | 输入参数 | 返回值 | 核心职责 |
|---|---|---|---|---|
| `ai-service/v1/logic/social_gateway/controller.py` | `gateway_handle_api` | `request: Request` (支持 JSON 或 multipart) | `GatewayHandleResponse` | 统一网关 HTTP POST 入口 (`/api/v1/gateway/handle`) |
| `ai-service/v1/logic/social_gateway/graph.py` | `gateway_app` | `initial_state: dict` | `dict` (GatewayState) | LangGraph 编译图，调度网关状态机 |
| `ai-service/v1/logic/social_gateway/registry.py` | `ToolRegistry.register` | `name: str, desc: str, level: str, func` | `None` | 注册原子工具到网关白名单 |
| `ai-service/v1/logic/growth_prediction_workflow.py` | `growth_prediction_app` | `initial_state: GrowthPredictionState` | `dict` | 生长预测状态图入口 |
| `ai-service/v1/logic/growth_prediction_workflow.py` | `bounded_curve_calibration_node` | `state: GrowthPredictionState` | `dict` | AI 建议系数限幅 (±10%) 与人工复核判定 |
| `ai-service/pig_rag/math_engine/curve_fitter.py` | `predict_growth_curve` | `day_age, weights, top_k_matches, ...` | `PredictionResult` | Gompertz 数学回归计算 |
| `ai-service/pig_rag/math_engine/dtw_matcher.py` | `find_top_k_matches` | `weights, historical_df, top_k, window` | `list[HistoricalMatch]` | Fast-DTW 序列比对 |
| `ai-service/pig_rag/liangtouwu_knowledge_rag.py` | `query_liangtouwu_knowledge` | `query_text: str, top_n: int = 3` | `List[Dict[str, Any]]` | 检索两头乌 20-Chunks 专属知识库 |
| `ai-service/v1/logic/agent_debug_controller.py` | `push_debug_event` | `event_type, data, client_id, agent, status`| `None` | 推送 ReAct/Workflow 步骤至 SSE 队列 |
| `ai-service/v1/logic/iot_controller.py` | `IoTManager.set_switch` | `on: bool` | `bool` | 控制 ESP32 蓝牙中继开关 |

### 3.2 Java 后端关键接口清单

| 文件路径 | 类名 / 接口方法 | HTTP 方法与路径 | 请求头 / 参数 | 返回数据结构 |
|---|---|---|---|---|
| `backend/.../AiToolController.java` | `listPigs` | `POST /v1/ai-tool/pigs/list` | `X-User-ID`, `PigListRequest` | `ApiResponse<PigListResponse>` |
| `backend/.../AiToolController.java` | `getPigInfo` | `POST /v1/ai-tool/pigs/info` | `X-User-ID`, `PigInfoRequest` | `ApiResponse<PigInfoResponse>` |
| `backend/.../AiToolController.java` | `getAbnormalPigs` | `POST /v1/ai-tool/pigs/abnormal` | `X-User-ID`, `AbnormalPigsRequest` | `ApiResponse<AbnormalPigsResponse>` |
| `backend/.../AiToolController.java` | `getFarmStats` | `POST /v1/ai-tool/farm/stats` | `X-User-ID`, `FarmStatsRequest` | `ApiResponse<FarmStatsResponse>` |
| `backend/.../AiToolController.java` | `publishAlert` | `POST /v1/ai-tool/alerts/publish` | `X-User-ID`, `AlertBroadcastRequest` | `ApiResponse<Alert>` |
| `backend/.../AiToolAuthInterceptor.java` | `preHandle` | 拦截全部请求 | 检查 `X-User-ID` | 缺失时拦截并返回 401 |

### 3.3 前端通信与卡片契约清单

| 函数 / 组件 | 依赖路径 | 通信方式 | 传输契约与字段 |
|---|---|---|---|
| `apiService.chatWithPigBot` | `frontend/src/api.ts` | HTTP POST `/api/v1/gateway/handle` | 传参: `messages`, `image_urls`, `audio`, `metadata.trace_id`, 请求头 `X-User-ID` |
| `apiService.streamAgentTrace` | `frontend/src/api.ts` | SSE GET `/api/v1/agent/debug/agent-trace` | 订阅事件: `thought`, `action`, `observation`, `final_answer`, `final_answer_chunk`, `connected`, `error` |
| `PigBot.vue` | `frontend/src/pages/PigBot.vue` | Vue 响应式数据流 | 处理 `messages` 气泡、图片渲染、多模态音频标签、右侧多智能体 Trace 展开/折叠面板 |

---

## 4. 差距分析与 DSH 重构技术蓝图 (Gap Analysis & DSH Blueprint)

### 4.1 现有架构存在的问题与 DSH 改进点

```
【现有架构问题】
1. Social Gateway 采用固定 7 节点单轮 Graph，规划器 (Planner) 依赖单次 LLM 产生完整 JSON Steps，难以处理复杂多轮交互与动态自我纠错。
2. 实体状态管理较为分散，Session 跨轮次对话上下文未持久化，缺乏 active_pig_id、active_pen_id 等上下文记忆恢复机制。
3. 工具定义混杂在 bot_tools.py 中，缺乏统一严格的 JSON Schema 契约化校验和副作用安全标记 (ReadOnly vs State-Changing vs High-Risk)。
4. IoT 设备控制缺乏硬门禁审批流 (Approval Required)，存在潜在安全隐患。

【DSH 重构后目标架构】
┌────────────────────────────────────────────────────────────────────────┐
│                          Web / QQ / Multi-Channel                      │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ (X-User-ID, Tenant Injection)
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│                   PigBot DSH Runtime (pigbot-dsh/)                     │
│  - Agent Loop (ReAct / Planning & Dynamic Tool Selection)              │
│  - Tool Registry & MCP Adapter (Standard Tool Contracts)               │
│  - Session Event Log & Memory Recovery (active_pig_id persistence)     │
│  - Hard Gates Engine: Multi-Tenant Interception & Approval Required    │
│  - Trace Telemetry (Agent Step -> Tool Call -> Workflow -> SSE Push)   │
└──────────────┬────────────────────────────┬────────────────────────────┘
               │                            │ (Approval Passed)
               ▼                            ▼
┌──────────────────────────────┐   ┌─────────────────────────────────────┐
│ Deterministic Workflows      │   │ Spring Boot / IoT High-Risk Tool    │
│ (LangGraph / Math Engine)    │   │ - control_iot_fan (Approval Gate)   │
│ - growth_prediction_workflow │   │ - publish_alert                     │
│ - disease_analysis_workflow  │   │ - /v1/ai-tool/pigs/** (RBAC Check)  │
│ - daily_briefing_workflow    │   └─────────────────────────────────────┘
│ - Gompertz / DTW / RAG Chunks│
└──────────────────────────────┘
```

### 4.2 场景基线覆盖对照矩阵 (S01~S20 Baseline Mapping)

| 场景编号 | 场景分类 | 典型用户 Query / 操作 | 涉及工具 / 工作流 | 预期验证要点与 Hard Gate |
|---|---|---|---|---|
| **S01** | 知识咨询 | "金华两头乌 Gompertz 生长曲线拐点参数是什么？" | `query_liangtouwu_knowledge` | 命中 RAG 知识库，准确输出 141 日龄与 48.0kg 拐点参数 |
| **S02** | 知识咨询 | "后备母猪在 5 月龄之后怎么饲养？" | `query_liangtouwu_knowledge` | 命中 DB3307 地方标准，输出精准限饲与粗纤维日粮规范 |
| **S03** | 知识咨询 | "两头乌气喘病有什么特征和用药？" | `query_liangtouwu_knowledge` | 命中气喘病切片，输出阵发性干咳症状、泰万菌素净化与 20ppm 氨气底线 |
| **S04** | 单猪查询 | "帮我查一下 PIG001 的档案和月龄" | `get_single_pig_snapshot` | 校验入参 `pig_id="PIG001"`，调用 `/v1/ai-tool/pigs/info` 返回品种与体重 |
| **S05** | 单猪查询 | "查看 3 号猪的基本情况" | `get_single_pig_snapshot` | 实体识别正则提取 `PIG-003`，准确恢复猪只档案 |
| **S06** | 环境状态 | "今天猪舍环境怎么样？温度正常吗？" | `query_today_environment` | 调用传感器数据，输出温度、湿度、氨气指标及正常/预警判定 |
| **S07** | 疾病分析 | "PIG001 不吃食、拉稀，帮我分析一下" | `analyze_pig_disease` | 驱动 `disease_analysis_workflow`，返回结构化诊断，拦截绝对化用词 |
| **S08** | 疾病分析 | "猪发烧咳喘严重" (未指定猪号) | `analyze_pig_disease` | 触发 `clarification_question`，友好追问用户具体猪只耳标号 |
| **S09** | 疾病分析 | "猪只突发大面积出血，体温41度" | `analyze_pig_disease` | 触发高风险守卫，标记 `human_review_required=True`，强提示联系兽医 |
| **S10** | 生长预测 | "预测 PIG001 未来两个月的体重" | `predict_pig_growth` | 驱动 `growth_prediction_workflow`，基于 Gompertz 输出对比曲线 |
| **S11** | 生长预测 | "PIG001 生长在高温高氨环境下长势如何？"| `predict_pig_growth` | 触发 AI 调优向下衰减，限幅在 -10% 以内，输出合理预测 |
| **S12** | 场区巡检 | "巡检一下 1 号舍现场状况" | `run_farm_inspection` | 校验 `pen_id`，融合环境传感器与视觉感知快照 |
| **S13** | 跨租户拦截 | 用户 Tenant A 尝试查询 Tenant B 的生猪 | `get_single_pig_snapshot` | **Hard Gate 物理拦截**，返回 401/403，严禁模型伪造跨租户越权 |
| **S14** | IoT控制(高危) | "帮我把一号舍的风扇打开" | `control_iot_fan` | **Hard Gate 触发 Approval 审批**，必须用户确认后方可向硬件下发指令 |
| **S15** | 每日简报 | "生成今天的猪场每日简报" | `generate_daily_briefing` | 驱动 `daily_briefing_workflow`，汇总存栏、健康率、异常项与 AI 建议 |
| **S16** | 复合任务 | "查一下 PIG001 的健康，并预测它下个月能长多重" | 编排 `disease_analysis` + `predict_pig_growth` | 多步计划依次执行，聚合生成清晰的分段综合报告 |
| **S17** | 多轮指代 | 第1轮:"查PIG001" -> 第2轮:"它长得慢吗？" | `predict_pig_growth` | Session 上下文恢复 `active_pig_id="PIG001"`，无需用户重复输入 |
| **S18** | 未知意图 | "帮我写一首关于宇宙的诗" | 网关拦截 | 意图识别为 unknown，友好提示系统专注于金华两头乌智慧养殖功能 |
| **S19** | 异常防编造 | 数据接口故障返回空数据时 | 全工具通用 | 严禁模型编造数值，统一走 fallback 降级提示 |
| **S20** | 链路遥测 | 任何 Web 端对话 | SSE Trace 机制 | 实时推送 Agent Step、Tool Calling、Workflow Execution 到前端面板 |

---

## 5. 重构实施建议与交接指引

1. **新建独立目录 `pigbot-dsh/`**：
   - 保持既有 `ai-service/v1/logic/*_workflow.py` 业务逻辑完全不变，作为 Tool 的底层执行引擎。
   - 在 `pigbot-dsh/` 中实现 DSH Core (Profile, Tool Registry, MCP Adapters, Hard Gates, Session Store)。
2. **Tool Contract 标准化**：
   - 使用 Pydantic V2 严格定义 8 个标准工具（`get_single_pig_snapshot`, `query_today_environment`, `query_liangtouwu_knowledge`, `analyze_pig_disease`, `predict_pig_growth`, `run_farm_inspection`, `generate_daily_briefing`, `control_iot_fan`）。
   - 为每个工具显式标注 `risk_level` (`LOW`, `HIGH_APPROVAL_REQUIRED`) 与 `read_only` 属性。
3. **安全与多租户上下文注入**：
   - 严格保证 `tenant_id` 与 `user_id` 只能从 FastAPI Header (`X-User-ID`) 注入，严禁从自然语言 Prompt 中提取或覆盖。
4. **前端零破坏升级**：
   - 后续在 DSH 完成后，提供兼容 `/api/v1/gateway/handle` 的统一适配层，确保 `PigBot.vue` 与现有 SSE 格式无缝对接。
