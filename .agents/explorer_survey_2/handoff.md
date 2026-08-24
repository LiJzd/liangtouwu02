# Handoff Report — Spec Miner (explorer_survey_2)

## 1. Observation
- **`ORIGINAL_REQUEST.md`** 要求完成两项核心规范的详尽勘测：(1) S01~S20 核心业务场景 Baseline 提取；(2) 7 大标准原子 Tool 的契约规范（JSON Schema、租户注入、超时控制、副作用标记）与 Gompertz/DTW 数学计算防幻觉规约。
- **底层工具实现勘测 (`ai-service/v1/logic/bot_tools.py`)**:
  - `tool_get_pig_info_by_id` (Line 301): 基于 Java 后端接口查询单猪耳标、健康状态与 lifecycle 数组。
  - `tool_query_env_status` (Line 425): 读取 IoT 传感器温湿度、氨气等指标。
  - `tool_query_pig_disease_rag` (Line 359): 查询猪病知识与诊断建议。
  - `tool_capture_pig_farm_snapshot` (Line 982): 视觉视频截帧与 YOLOv8/v10 目标检测及姿态计数。
  - `control_iot_fan` / `query_fan_status` (Line 1225, 1248): 经 ESP32 串口/蓝牙控制风机开关。
- **确定性工作流实现勘测**:
  - `ai-service/v1/logic/disease_analysis_workflow.py` (Line 209~260): 定义了 `extract_disease_request_node`、`medical_safety_guard_node` 与 `fallback_node`，高危病症强制设置 `human_review_required=True` 并将断言替换为“疑似”。
  - `ai-service/v1/logic/growth_prediction_workflow.py` (Line 125~260): 定义了 `baseline_growth_model_node`、`ai_growth_adjustment_node` 与 `bounded_curve_calibration_node`，将 AI 调整比例严格限幅在 $[-0.10, +0.10]$ 区间。
  - `ai-service/v1/logic/daily_briefing_workflow.py` (Line 182~282): 定义了 `compute_abnormal_items_node`、`briefing_safety_and_consistency_guard_node` 与 `fallback_briefing_node`，防止数字编造。
- **数学引擎与防幻觉模型勘测**:
  - `ai-service/pig_rag/math_engine/curve_fitter.py` (Line 60~230): 实现 Gompertz 方程 $W(t) = A \cdot \exp(-b \cdot \exp(-c \cdot t))$，基准参数 $A=135.0, b=4.5, c=0.012$，参数拟合边界 $A \in [80, 200], b \in [1, 10], c \in [0.005, 0.025]$。
  - `ai-service/pig_rag/math_engine/dtw_matcher.py` (Line 41~160): 实现带 Sakoe-Chiba 带宽（$w=30$天）与 Z-Score 标准化的 Fast-DTW 序列对齐，以及 Top-K 距离倒数加权。
  - `ai-service/pig_rag/liangtouwu_knowledge_rag.py` (Line 47~208): 固化了 20 个金华两头乌专属高质量知识切片（包含品种品系、DB3307地方标准、生长拐点141天/48kg、气喘病净化、JH-T2T基因组等）。
- **多租户与安全拦截勘测**:
  - `backend/liangtouwu-business/src/main/java/com/liangtouwu/business/interceptor/AiToolAuthInterceptor.java` (Line 23~45): 强制校验 `X-User-ID` Header，缺失时直接返回 HTTP 401。
  - `ai-service/v1/logic/social_gateway/permission.py` (Line 10~58): 校验用户绑定状态与 L0~L3 权限等级。
  - `ai-service/v1/logic/social_gateway/schemas.py` (Line 18~93): 统一定义 `UserContext`, `ExecutionPlan`, `PlanStep`, `GatewayState`。

## 2. Logic Chain
1. 基于上述真实代码与数据结构观察，现有系统已具备 LangGraph 确定性工作流、Gompertz/DTW 数值引擎、RAG 向量库及三端拦截器，但各工具的契约定义分散在 Python 函数与 Java Controller 中，缺乏统一严格的 JSON Schema 与 DSH 运行时标准适配。
2. 通过分析业务功能与现有测试集（`test_disease_workflow.py`、`test_growth_prediction_workflow.py`、`test_daily_briefing_workflow.py`、`test_farm_inspection.py`、`test_unified_gateway.py`），成功归纳并严密定义了涵盖全生命周期的 S01~S20 核心业务场景基线。
3. 按照 DSH 调度规范，将 7 大业务能力（单猪画像、微环境、两头乌知识、疾病诊断、生长预测、现场巡检、每日简报）以及高危 IoT 设备控制，抽象为符合 JSON Schema Draft-07 的标准化 Tool Contract，明确定义了输入、输出、租户注入、超时策略及副作用标记。
4. 针对生长预测数值真实性，基于 `curve_fitter.py` 与 `growth_prediction_workflow.py` 的算法参数，确立了双轨数据流物理隔离规则、Scipy 拟合硬边界 $A \in [80, 200]$、大模型调优硬限幅 $[-10\%, +10\%]$、以及前端直连 `curve_data` 事件流的防幻觉规范。

## 3. Caveats
- 本次勘测完全为只读探查，未对现有运行代码和数据库做出任何破坏性修改。
- 实际生产中 ESP32 硬件设备若在非串口环境运行，会自动退化为 Simulated 模式，不影响契约有效性。

## 4. Conclusion
- 已完整产出规范文档 `.agents/explorer_survey_2/survey_specs_contracts.md`，文档完整包含：
  1. Features Discovered 表格 (F01~F20)
  2. Edge Cases 表格 (E01~E12)
  3. S01~S20 场景基线详述（含输入、路由、预期输出、不变式约束）
  4. 7 大标准原子工具 + IoT L2 高危工具的强类型 JSON Schemas 与执行契约
  5. Gompertz 与 DTW 数学计算防大模型篡改/幻觉的完整数学公式与双轨数据流硬门禁
- 勘测任务全部达成，可直接作为后续 DSH Harness 运行时构建与基线回归测试开发的权威规范。

## 5. Verification Method
- **文件查验**: 查看 `.agents/explorer_survey_2/survey_specs_contracts.md`，确认包含 S01~S20 所有场景和 7 大工具的完整 JSON Schema。
- **现有测试套件验证**: 运行 `pytest ai-service/tests` 验证现有工作流与网关基线行为：
  ```bash
  cd ai-service
  pytest tests/test_disease_workflow.py tests/test_growth_prediction_workflow.py tests/test_daily_briefing_workflow.py tests/test_farm_inspection.py tests/test_architecture_isolation.py
  ```
