# 🤝 交接文档 (HANDOFF.md)

## 📌 当前状态
- **当前分支**: `master`
- **本轮完成里程碑**: Milestone 2 (M2: Atomic Tool Contracts & MCP Protocol Adapter)
- **完成时间**: 2026-08-22

---

## 🚀 本轮完成内容
1. **建立原子工具契约与类型系统 (`ai-service/pigbot-dsh/tools/contracts.py`)**:
   - 定义严格的四级安全风险分级模型 `RiskLevel` (L0: 只读幂等, L1: 确定性算法/工作流, L2: 写/告警, L3: 高危硬件/IoT 门禁)。
   - 建立网关安全上下文 `SecurityContext`、统一执行结果 `ToolResult` 与工具元数据契约 `ToolContract`。
   - 实现 Pydantic 模型向标准 **JSON Schema Draft-07** 的无损转换器 `convert_pydantic_to_draft07`，100% 通过 `jsonschema.Draft7Validator.check_schema()` 检验。
2. **构建动态工具注册与执行引擎 (`ai-service/pigbot-dsh/tools/registry.py`)**:
   - 实现 `ToolRegistry` 与 `@tool` 声明式装饰器，支持参数自动校验、前置/后置 Telemetry 生命周期 Hook。
   - 内置指数退避重试 (Exponential Backoff)、精确超时熔断 (Asyncio Timeout) 与服务熔断保护 (CircuitBreaker 状态机)。
   - 针对 L3 高危操作实现 `approval_ticket` 自动挂起与二次确认凭证校验硬门禁。
3. **实现 MCP (Model Context Protocol) 标准适配器 (`ai-service/pigbot-dsh/tools/mcp_adapter.py`)**:
   - 严格兼容 Anthropic MCP 协议规范 (2024-11-05) 与标准 JSON-RPC 2.0 规范。
   - 完整支持 `initialize` 握手、`tools/list` 工具发现与 `tools/call` 执行分发及标准化错误码处理 (-32700, -32600, -32601, -32602, -32603)。
4. **标准化实现 8 大领域原子工具 (`ai-service/pigbot-dsh/tools/definitions/`)**:
   - `get_single_pig_snapshot` (L0): 单猪实时画像与全生命周期时序查询。
   - `query_today_environment` (L0): 猪舍微环境多传感器实时状态与舒适度研判。
   - `query_liangtouwu_knowledge` (L0): 两头乌品种与地方标准知识库向量/规则检索。
   - `analyze_pig_disease` (L1): 疾病分析确定性工作流与医疗安全守卫（阻断处方并强制疑似）。
   - `predict_pig_growth` (L1): Gompertz 生物方程基准拟合 + DTW 历史相似加权 + 认知轨 [-10%, +10%] 硬限幅防篡改。
   - `run_farm_inspection` (L1): 猪舍现场 YOLO 目标检测体态分类与微环境图文巡检。
   - `generate_daily_briefing` (L1): 四维全场态势运营日报聚合与持久化。
   - `control_iot_device` (L3): 猪舍主风机/水阀硬件控制，强制挂起审批单 (ApprovalTicket) 并校验凭证。
5. **编写 35 项契约与单元测试套件 (`ai-service/pigbot-dsh/tests/test_tool_contracts.py`)**:
   - 覆盖 JSON Schema 校验、正常调用、非法入参拦截、L3 门禁挂起/放行、超时熔断、重试恢复、熔断器熔断、MCP JSON-RPC 标准调用与双轨数学防篡改。

---

## 📂 重要文件清单
- 工具契约定义: [`ai-service/pigbot-dsh/tools/contracts.py`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/ai-service/pigbot-dsh/tools/contracts.py)
- 工具注册与执行引擎: [`ai-service/pigbot-dsh/tools/registry.py`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/ai-service/pigbot-dsh/tools/registry.py)
- MCP 协议适配器: [`ai-service/pigbot-dsh/tools/mcp_adapter.py`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/ai-service/pigbot-dsh/tools/mcp_adapter.py)
- 8 大原子工具实现: [`ai-service/pigbot-dsh/tools/definitions/`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/ai-service/pigbot-dsh/tools/definitions/)
- 工具包统一导出: [`ai-service/pigbot-dsh/tools/__init__.py`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/ai-service/pigbot-dsh/tools/__init__.py)
- M2 契约与单元测试集: [`ai-service/pigbot-dsh/tests/test_tool_contracts.py`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/ai-service/pigbot-dsh/tests/test_tool_contracts.py)

---

## 🔍 验证结果
- **M2 契约测试**: `.\venv\Scripts\python.exe -m pytest pigbot-dsh/tests/ -v`
  - **35 passed in 6.69s (100% 通过率)**
- **M1+M2 回归测试**: `.\venv\Scripts\python.exe -m pytest pigbot-dsh/tests/ tests/test_scenario_baseline_s01_s20.py -v`
  - **55 passed in 11.12s (100% 通过率)**
- **Draft-07 Schema 合规率**: 100%（所有 8 工具输入输出 Schema 均通过 Draft7Validator 静态校验）。

---

## 💡 下一步建议 (给 M3 / 后续 Agent)
1. 启动 **Milestone 3 (M3: PigBot DSH Core Runtime)** 开发：
   - 实现 10-State 确定性 FSM Agent Loop (`pigbot-dsh/runtime/agent_loop.py` & `fsm.py`)。
   - 实现不可变 JSONL Session Event Log 状态存储与多轮实体消解引擎 (`pigbot-dsh/session/`)。
   - 对接 M2 的 `ToolRegistry` 与 `McpProtocolAdapter`，在 Agent Loop 中按 `ToolContract` 进行自动化决策与执行分发。
2. 保持 `test_tool_contracts.py` 与 `test_scenario_baseline_s01_s20.py` 作为持续回归守护网。

---

## ⚠️ 已知问题 / 注意事项
- 执行 pytest 测试时必须指定环境变量 `$env:PYTHONUTF8="1"` 以保障中文控制台输出无损。
- ESP32 硬件在无物理串口接入时自动平滑运行在模拟演示模式。
