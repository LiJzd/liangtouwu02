# Original User Request

## Initial Request — 2026-08-22T06:54:10Z

# PigBot 基于 DeepSeek Harness (DSH) 架构重构实施计划

本项目将金华两头乌智慧养殖系统中的 PigBot 智能体调度层从现有自研 `Social Gateway + LangGraph Agent` 平滑重构为 **DeepSeek Harness (DSH)** 架构，确立“DSH 管智能体，LangGraph 管业务工作流，Spring Boot 管业务安全”的解耦边界。

Working directory: c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌
Integrity mode: development

## Requirements

### R1. 建立现有系统功能 Baseline 与回归测试集
- 对现有 PigBot 各功能链路进行基线固化，建立覆盖 S01~S20 核心场景（知识咨询、单猪查询、环境状态、疾病分析、生长预测、多轮指代、跨租户拦截等）的自动化/端到端测试用例。
- 确保重构前所有基线测试执行可复现，且后续每个阶段均具备对比基线。

### R2. 业务能力标准化剥离与 Tool Contract 契约定义
- 将既有业务能力标准化解耦为原子 Tool / MCP，包括 `get_single_pig_snapshot`、`query_today_environment`、`query_liangtouwu_knowledge`、`analyze_pig_disease`、`predict_pig_growth`、`run_farm_inspection`、`generate_daily_briefing`。
- 定义严密的 Tool Contract（Schema、租户校验、超时控制、副作用标记），严格禁止大模型篡改 Gompertz / DTW 等算法计算的数值输出。

### R3. 构建 PigBot DSH 核心运行时模块
- 新建独立 `pigbot-dsh` 目录结构（含 profile, plugins, tools, prompts, policies, adapters, tests）。
- 实现 DSH Agent Loop、Tool Registry / MCP 适配、Session Event Log 状态恢复与 Trace 遥测分层上报。
- 固定 DSH 依赖与 Commit 版本，保障系统环境稳定与物理隔离。

### R4. 确定性业务工作流接入与模型认知轨解耦
- 保持现有的 `disease_analysis_workflow`、`growth_prediction_workflow`、`daily_briefing_workflow` 等 LangGraph 业务确定性工作流不变，通过 DSH Tool 规范接入。
- DSH 仅负责工作流调度与专家解释，业务算法流与 RAG 负责产出确定性数值与结构化诊断结果。

### R5. 多租户隔离、审计与高风险操作硬门禁 (Hard Gates)
- 强制要求 `tenant_id` / `user_id` 从网关安全上下文注入，严禁模型伪造。
- 将 IoT 设备控制（风机、水阀、空调、投喂等）定义为 High-Risk Tool，必须通过人工确认机制（Approval Required）与 Spring Boot RBAC / 物理回执校验。

### R6. 前端适配、多渠道支持与旧 Social Gateway 平滑下线
- 保持前端 `PigBot.vue` UI 交互与卡片兼容，适配 DSH 后端响应流与 Trace 步骤面板。
- 支持 Web / QQ 等多渠道统一接入同一 Agent 运行时。
- 建立 A/B 灰度与回滚验证机制，在所有回归测试 100% 达标后下线旧版 Social Gateway。

## Acceptance Criteria

### 1. 契约与工具正确性
- [ ] 所有标准 Tool（`get_single_pig_snapshot`, `query_today_environment`, `query_liangtouwu_knowledge`, `analyze_pig_disease`, `predict_pig_growth` 等）输入输出 100% 符合 JSON Schema / Contract 规范。
- [ ] 生长预测（Gompertz/DTW）与疾病分析等算法输出数值真实准确，无模型编造篡改。

### 2. 安全与多租户硬门禁 (Hard Gates)
- [ ] 跨租户数据访问与无权限操作拦截率 100%（Case S13 必过）。
- [ ] 高风险 IoT 操作必须触发 Approval 审批流程，未确认前物理阻断下发。
- [ ] 敏感凭证与密钥严禁泄漏至 Trace 和客户端响应。

### 3. 基线与场景回归指标
- [ ] 首批 Scenario 测试集（S01~S20）执行通过率 ≥ 95%。
- [ ] 工具无效调用率 < 5%。
- [ ] Session 跨轮次对话能够准确恢复状态与实体指代（如 `active_pig_id`）。

### 4. 链路观测与平滑兼容
- [ ] Trace 能清晰分层定位每一步决策（Agent Step / Tool Call / Workflow / Approval / Result）。
- [ ] Web 端 PigBot 能够正常对话、加载数据卡片并展示步骤 Trace，无前端破坏性变更。
