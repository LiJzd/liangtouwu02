# 🐖 PigBot 基于 DeepSeek Harness (DSH) 架构重构技术蓝图
## 核心运行时、安全硬门禁与前端集成架构设计方案

---

## 1. 总体设计原则与三层解耦边界

在金华两头乌智慧养殖（掌上明猪）系统中，随着业务复杂度增加，原有的 `Social Gateway + 单体 LangGraph 循环` 面临职责边界模糊、状态恢复困难、跨租户与硬件安全控制弱等挑战。本次重构确立 **“三层解耦”** 核心边界：

```
┌──────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                1. DSH 智能体认知与调度中枢 (pigbot-dsh)                           │
│  - 状态管理: Session Event Log 状态恢复与跨轮次实体解析 (active_pig_id, active_pen_id)           │
│  - 意图感知: DeepSeek LLM 多轮推理、思维链追踪、意图分类与参数提取                                 │
│  - 调度路由: 基于 MCP/Tool Contract 动态注册与路由调度 (业务工作流 / 原子工具 / IoT 硬件指令)       │
│  - 审计拦截: 风险等级评估、Approval Required 状态挂起与恢复、分层 Trace 遥测                      │
└─────────────────────────────────┬───────────────────────────────┬────────────────────────────────┘
                                  │ 触发确定性业务工作流            │ 校验权限与调用业务数据
                                  ▼                               ▼
┌──────────────────────────────────────────────────┐ ┌───────────────────────────────────────────────┐
│     2. LangGraph 业务确定性工作流层 (Python)     │ │        3. Spring Boot 业务中枢与安全底座      │
│  - 疾病诊断流 (disease_analysis_workflow)        │ │  - 身份与租户认证 (JWT, X-User-ID, RBAC)    │
│  - 生长预测流 (growth_prediction_workflow)       │ │  - 跨租户物理数据隔离 (MyBatis Plus 拦截)   │
│  - 每日简报流 (daily_briefing_workflow)          │ │  - 高风险 IoT 审批单核发与加密回执校验        │
│  - 生物算法: Gompertz 曲线拟合 + DTW 相似度计算   │ │  - MySQL 8.0 事务持久化 & 审计日志归档       │
│  - 严禁大模型篡改纯数值计算结果 (不可篡改红线)     │ │  - 硬件控制物理中继 (ESP32 COM11 / 继电器)  │
└──────────────────────────────────────────────────┘ └───────────────────────────────────────────────┘
```

### 核心设计原则
1. **DSH 管智能体 (Agent Cognition & Orchestration)**：专注于多轮会话管理、意图识别、参数完备性检查、工具调用规划与解释生成。
2. **LangGraph 管工作流 (Deterministic Workflows)**：专注于长链条业务算法、多步骤数据采集与严密的数学拟合计算（Gompertz/DTW/RAG），杜绝自由 Agent 循环中的数值幻觉。
3. **Spring Boot 管业务安全 (Security, RBAC & Physical IoT)**：作为企业级安全中枢，强制下发租户上下文、核实用户权限、处理高风险审批单、执行最终数据库事务与硬件指令下发。

---

## 2. DSH 核心运行时架构 (`pigbot-dsh`)

### 2.1 模块目录结构规范

新建独立的 `ai-service/pigbot-dsh` 顶级模块，与原 `v1/` 解耦共存，确保物理隔离与独立测试：

```text
ai-service/pigbot-dsh/
├── profile/                         # 智能体画像与角色人格配置
│   ├── pigbot_profile.yaml          # 掌上明猪专家画像、语气、默认配置
│   └── channel_profiles/            # 渠道特性画像 (Web / QQ / WeChat)
├── plugins/                         # 插件扩展机制
│   ├── base_plugin.py               # 插件基类与生命周期 Hook
│   ├── memory_plugin.py             # 短期/工作记忆注入插件
│   └── rate_limit_plugin.py         # 频率限制与并发保护插件
├── tools/                           # 原子 Tool Contract 契约实现与注册
│   ├── base_tool.py                 # Tool 抽象基类与 Pydantic Schema 约束
│   ├── registry.py                  # DSH 工具注册中心与 MCP Client 适配器
│   ├── schemas/                     # 7 大原子工具的输入输出 JSON Schema
│   │   ├── single_pig_schema.py
│   │   ├── env_query_schema.py
│   │   ├── knowledge_rag_schema.py
│   │   ├── disease_analysis_schema.py
│   │   ├── growth_predict_schema.py
│   │   ├── farm_inspection_schema.py
│   │   ├── daily_briefing_schema.py
│   │   └── iot_control_schema.py
│   └── wrappers/                    # 业务流与底层 API 适配包装器
├── prompts/                         # 结构化提示词模版库 (Jinja2 / YAML)
│   ├── system_prompt.j2             # 系统主提示词 (含租户隔离/防注入规约)
│   ├── intent_routing.j2            # 意图路由分类提示词
│   ├── clarification.j2             # 参数缺失友好追问模版
│   └── expert_explanation.j2        # 诊断与预测结果的农户友好化解释
├── policies/                        # 安全策略与规则引擎
│   ├── rbac_policy.py               # 角色权限等级校验 (L0 ~ L3)
│   ├── tenant_policy.py             # 多租户实体归属与越权检查
│   └── hard_gate_policy.py          # 高风险操作审批门禁策略
├── adapters/                        # 多渠道与前端适配层
│   ├── base_adapter.py              # 统一消息收发抽象
│   ├── web_sse_adapter.py           # PigBot.vue SSE / NDJSON 流式适配器
│   ├── qq_bot_adapter.py            # QQ 机器人适配器 (Guild / C2C)
│   └── spring_boot_client.py        # Spring Boot 后端 HTTP/RPC 安全通信客户端
├── runtime/                         # DSH Agent Loop 核心运行时
│   ├── agent_loop.py                # 状态机驱动的主 Agent Loop
│   ├── state_machine.py             # DSH 状态转移与生命周期管理器
│   ├── session_logger.py            # Session Event Log 不可变事件存储
│   └── trace_manager.py             # 分层 Trace 遥测与事件广播器
└── tests/                           # 单元测试与端到端场景基线测试
    ├── test_state_machine.py
    ├── test_event_log_recovery.py
    ├── test_tool_contracts.py
    ├── test_multi_tenant_isolation.py
    ├── test_approval_hard_gate.py
    └── scenarios/                   # S01 ~ S20 自动化回归测试集
```

---

### 2.2 DSH Agent Loop 状态机设计

DSH 核心 Agent Loop 采用确定性状态机（Deterministic Finite State Machine, FSM）驱动，彻底废弃不可控的黑盒死循环：

```
                ┌─────────────────────────────────────────────────────────────┐
                │                        [ 1. IDLE ]                          │
                │        等待客户端/渠道请求 (Web SSE / QQ / API Webhook)       │
                └──────────────────────────────┬──────────────────────────────┘
                                               │ 接收 UnifiedIncomingMessage
                                               ▼
                ┌─────────────────────────────────────────────────────────────┐
                │                     [ 2. CONTEXT_INIT ]                     │
                │ 注入 Gateway 安全上下文 (tenant_id, user_id, roles)           │
                │ 加载 Session Event Log 并重构会话状态 (active_pig_id)         │
                └──────────────────────────────┬──────────────────────────────┘
                                               │
                                               ▼
                ┌─────────────────────────────────────────────────────────────┐
                │                      [ 3. THINKING ]                        │
                │ LLM 认知推理：意图解析、参数提取、槽位校验、上下文理解       │
                └───────┬──────────────────────┬───────────────────────┬──────┘
                        │ 参数缺失             │ 需调用工具            │ 纯对话/追问
                        ▼                      ▼                       ▼
   ┌───────────────────────────┐ ┌───────────────────────────┐ ┌───────────────────────────┐
   │    [ 4. CLARIFICATION ]   │ │    [ 5. TOOL_ROUTING ]    │ │   [ 8. RESULT_SYNTHESIS ] │
   │ 生成友好追问 (引导农户)   │ │ 校验工具合约与 RBAC 权限  │ │ 整合上下文生成农户报告    │
   └─────────────┬─────────────┘ └─────────────┬─────────────┘ └─────────────┬─────────────┘
                 │                             │                             │
                 │              ┌──────────────┴──────────────┐              │
                 │              │                             │              │
                 │       [高风险 L3 硬件操作]           [L0/L1/L2 业务操作]   │
                 │              │                             │              │
                 │              ▼                             ▼              │
                 │ ┌─────────────────────────┐  ┌──────────────────────────┐ │
                 │ │ [ 6. APPROVAL_SUSPENDED]│  │[ 7. WORKFLOW_DISPATCH ]  │ │
                 │ │ 挂起任务，生成 TicketID  │  │ 执行 LangGraph 工作流   │ │
                 │ │ 等待 Spring Boot 审批回执│  │ 或原子 Tool (超时熔断)  │ │
                 │ └────────────┬────────────┘  └─────────────┬────────────┘ │
                 │              │ 审批通过 (Receipt)          │              │
                 │              ▼                             │              │
                 │ ┌─────────────────────────┐                │              │
                 │ │ [ 6b. HARDWARE_EXECUTE ]│                │              │
                 │ │ 物理中继下发 (COM11)    │                │              │
                 │ └────────────┬────────────┘                │              │
                 │              │                             │              │
                 │              └──────────────┬──────────────┘              │
                 │                             │ 返回结构化结果               │
                 │                             ▼                             │
                 │               ┌───────────────────────────┐               │
                 │               │   [ 8. RESULT_SYNTHESIS ] │◀──────────────┘
                 │               │ 结合算法结果生成农户解释    │
                 │               └─────────────┬─────────────┘
                 │                             │
                 ▼                             ▼
   ┌──────────────────────────────────────────────────────────────────────────┐
   │                        [ 9. EMITTING_STREAM ]                            │
   │           向客户端流式输出 Token 片段与 Trace 步骤 (SSE / WebSocket)      │
   └───────────────────────────────────┬──────────────────────────────────────┘
                                       │ 渲染完毕
                                       ▼
   ┌──────────────────────────────────────────────────────────────────────────┐
   │                          [ 10. COMPLETED ]                               │
   │        落盘 Session Event Log、归档 Trace 遥测、释放内存上下文           │
   └──────────────────────────────────────────────────────────────────────────┘
```

#### 状态转换表 (State Transition Matrix)

| 当前状态 (`Current State`) | 触发事件 (`Trigger Event`) | 转换条件 (`Condition`) | 下一状态 (`Next State`) | 动作行为 (`Action`) |
| :--- | :--- | :--- | :--- | :--- |
| `IDLE` | `MSG_RECEIVED` | 收到用户消息 | `CONTEXT_INIT` | 提取网关 Header，初始化安全上下文 |
| `CONTEXT_INIT` | `CONTEXT_READY` | 租户合法且历史加载完成 | `THINKING` | 加载 Session Event Log，启动 LLM 推理 |
| `CONTEXT_INIT` | `AUTH_FAILED` | 缺失 `X-User-ID` 或未绑定 | `EMITTING_STREAM` | 直接下发 401/未绑定阻断提示并结束 |
| `THINKING` | `NEED_CLARIFICATION`| 意图明确但关键参数缺失 | `CLARIFICATION` | 生成针对性提问（如“请问是哪头猪？”） |
| `THINKING` | `TOOL_SELECTED` | 命中标准工具或工作流 | `TOOL_ROUTING` | 检查 Tool Schema 与 RBAC 权限等级 |
| `THINKING` | `DIRECT_REPLY` | 基础问候或通用知识 | `RESULT_SYNTHESIS` | 组织最终文本回复 |
| `TOOL_ROUTING` | `HIGH_RISK_DETECTED`| 工具为 L3 (IoT设备控制) | `APPROVAL_SUSPENDED`| 创建审批工单，下发挂起事件，等待回执 |
| `TOOL_ROUTING` | `PERMISSION_DENIED` | 租户不匹配或角色越权 | `RESULT_SYNTHESIS` | 记录安全拦截日志，输出越权拒绝提示 |
| `TOOL_ROUTING` | `SAFE_PASSED` | L0~L2 查询与算法流 | `WORKFLOW_DISPATCH` | 异步调用原子 Tool 或 LangGraph 状态图 |
| `APPROVAL_SUSPENDED`| `RECEIPT_RECEIVED` | 收到合法的 ApprovalReceipt | `HARDWARE_EXECUTE` | 验证签名通过，向 ESP32 串口下发指令 |
| `APPROVAL_SUSPENDED`| `TICKET_TIMEOUT` | 超时（默认 300s）未确认 | `RESULT_SYNTHESIS` | 释放挂起状态，提示“工单已超时失效” |
| `WORKFLOW_DISPATCH` | `DISPATCH_SUCCESS` | 工作流或原子工具返回 | `RESULT_SYNTHESIS` | 获取严谨数值输出，进入认知解释阶段 |
| `WORKFLOW_DISPATCH` | `DISPATCH_TIMEOUT` | 工具执行超时 (30s) | `RESULT_SYNTHESIS` | 触发熔断兜底，记录降级事件 |
| `RESULT_SYNTHESIS` | `SYNTHESIS_DONE` | 农户友好解释生成完毕 | `EMITTING_STREAM` | 将最终 Markdown 与结构化卡片推送到 SSE |
| `EMITTING_STREAM` | `STREAM_END` | 客户端接收完毕 | `COMPLETED` | 将当前轮次全量事件追加写入 Session Log |
| `ANY` | `FATAL_ERROR` | 发生未捕获系统异常 | `ERROR` | 兜底安全拦截，保护数据库事务并记录 Log |

---

### 2.3 Tool Registry 与 MCP (Model Context Protocol) 适配器

DSH 实现了原生兼容 Anthropic **Model Context Protocol (MCP)** 的工具适配协议，支持工具的动态发现、生命周期隔离与熔断管理：

```python
# ai-service/pigbot-dsh/tools/registry.py
from typing import Dict, Any, Optional, Callable, Awaitable
from pydantic import BaseModel
import asyncio
import logging
import time

logger = logging.getLogger("dsh.tool_registry")

class ToolContract(BaseModel):
    name: str
    description: str
    risk_level: str  # "L0" (Read-only), "L1" (Algorithmic), "L2" (Write/Alert), "L3" (Hardware/IoT)
    input_schema: Dict[str, Any]
    output_schema: Dict[str, Any]
    timeout_seconds: float = 30.0
    is_deterministic: bool = True  # True 表示纯数值/确定性算法，严禁大模型改写计算值

class DshToolRegistry:
    def __init__(self):
        self._tools: Dict[str, ToolContract] = {}
        self._handlers: Dict[str, Callable[[Dict[str, Any], Dict[str, Any]], Awaitable[Any]]] = {}
        self._circuit_breakers: Dict[str, Dict[str, Any]] = {}

    def register_tool(
        self,
        contract: ToolContract,
        handler: Callable[[Dict[str, Any], Dict[str, Any]], Awaitable[Any]]
    ):
        self._tools[contract.name] = contract
        self._handlers[contract.name] = handler
        self._circuit_breakers[contract.name] = {"failures": 0, "last_failure": 0, "open": False}
        logger.info(f"[DSH ToolRegistry] Registered tool: {contract.name} [{contract.risk_level}]")

    async def execute_tool(
        self, 
        tool_name: str, 
        args: Dict[str, Any], 
        security_context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        统一工具执行入口：包含熔断检测、入参校验、租户注入、超时控制与指标监控
        """
        if tool_name not in self._tools:
            raise ValueError(f"Tool '{tool_name}' is not registered in DSH Registry")

        contract = self._tools[tool_name]
        cb = self._circuit_breakers[tool_name]
        
        # 熔断器检查
        if cb["open"] and time.time() - cb["last_failure"] < 60:
            return {"success": False, "error": "CIRCUIT_OPEN", "message": f"工具 {tool_name} 暂时熔断中"}

        # 强制将安全上下文（租户与用户）注入参数中，防止模型篡改
        enforced_args = {**args, "_security_context": security_context}

        start_time = time.perf_counter()
        try:
            handler = self._handlers[tool_name]
            result = await asyncio.wait_for(
                handler(enforced_args, security_context),
                timeout=contract.timeout_seconds
            )
            cb["failures"] = 0
            cb["open"] = False
            duration_ms = (time.perf_counter() - start_time) * 1000
            return {
                "success": True,
                "tool": tool_name,
                "data": result,
                "is_deterministic": contract.is_deterministic,
                "duration_ms": duration_ms
            }
        except asyncio.TimeoutError:
            cb["failures"] += 1
            if cb["failures"] >= 3:
                cb["open"] = True
                cb["last_failure"] = time.time()
            logger.error(f"[DSH ToolRegistry] Tool {tool_name} timed out after {contract.timeout_seconds}s")
            return {"success": False, "error": "TIMEOUT", "message": f"工具执行超时 ({contract.timeout_seconds}s)"}
        except Exception as e:
            cb["failures"] += 1
            logger.error(f"[DSH ToolRegistry] Tool {tool_name} execution error: {e}", exc_info=True)
            return {"success": False, "error": "EXECUTION_ERROR", "message": str(e)}

dsh_tool_registry = DshToolRegistry()
```

---

### 2.4 Session Event Log 格式与状态恢复机制

DSH 摒弃了传统的全量上下文反复拼接机制，采用 **不可变事件溯源 (Immutable Event Sourcing)** 架构。每次会话生成独立的 JSONL 日志流，支持毫秒级状态重建与多轮指代（如 `active_pig_id`）精准捕获：

#### Event Log JSONL 数据契约规范

```json
{"event_id": "evt_1001", "session_id": "sess_web_88231", "trace_id": "tr_20260822_01", "timestamp": "2026-08-22T14:50:00.120Z", "event_type": "SESSION_START", "payload": {"tenant_id": "tenant_jinhua_01", "user_id": "user_farmer_zhang", "channel": "web"}}
{"event_id": "evt_1002", "session_id": "sess_web_88231", "trace_id": "tr_20260822_01", "timestamp": "2026-08-22T14:50:00.200Z", "event_type": "USER_INPUT", "payload": {"text": "3号舍的5号猪今天长势怎么样？未来几天能长几斤？", "images": []}}
{"event_id": "evt_1003", "session_id": "sess_web_88231", "trace_id": "tr_20260822_01", "timestamp": "2026-08-22T14:50:01.050Z", "event_type": "STATE_ENTITY_EXTRACTED", "payload": {"entities": {"active_pig_id": "PIG005", "active_pen_id": "PEN_03"}}}
{"event_id": "evt_1004", "session_id": "sess_web_88231", "trace_id": "tr_20260822_01", "timestamp": "2026-08-22T14:50:01.120Z", "event_type": "TOOL_INVOKED", "payload": {"tool_name": "predict_pig_growth", "args": {"pig_id": "PIG005", "range_days": 7}, "risk_level": "L1"}}
{"event_id": "evt_1005", "session_id": "sess_web_88231", "trace_id": "tr_20260822_01", "timestamp": "2026-08-22T14:50:02.800Z", "event_type": "TOOL_RESULT_OBSERVED", "payload": {"tool_name": "predict_pig_growth", "success": true, "raw_data": {"current_weight": 42.5, "predicted_weight_7d": 45.8, "daily_gain_g": 471.4, "curve_type": "Gompertz"}}}
{"event_id": "evt_1006", "session_id": "sess_web_88231", "trace_id": "tr_20260822_01", "timestamp": "2026-08-22T14:50:03.500Z", "event_type": "AGENT_FINAL_ANSWER", "payload": {"reply": "5号猪（耳标 PIG005，3号舍）当前体重为 42.5kg。根据金华两头乌 Gompertz 生长模型预测，未来 7 天日增重约为 471g，预计 7 天后体重达到 45.8kg，长势良好。"}}
```

#### 会话状态重建算法 (State Reconstruction Engine)

```python
# ai-service/pigbot-dsh/runtime/session_logger.py
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
import json
import os

@dataclass
class ReconstructedSessionState:
    session_id: str
    tenant_id: str
    user_id: str
    active_pig_id: Optional[str] = None
    active_pen_id: Optional[str] = None
    active_camera_id: Optional[str] = None
    pending_approval_ticket: Optional[str] = None
    recent_dialogue_turns: List[Dict[str, str]] = field(default_factory=list)
    state_variables: Dict[str, Any] = field(default_factory=dict)

class SessionLogger:
    def __init__(self, log_dir: str = "./logs/dsh_sessions"):
        self.log_dir = log_dir
        os.makedirs(log_dir, exist_ok=True)

    def _get_log_path(self, session_id: str) -> str:
        return os.path.join(self.log_dir, f"{session_id}.jsonl")

    async def append_event(self, session_id: str, event_type: str, payload: Dict[str, Any], trace_id: str):
        event = {
            "event_id": f"evt_{int(time.time()*1000)}",
            "session_id": session_id,
            "trace_id": trace_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": event_type,
            "payload": payload
        }
        log_path = self._get_log_path(session_id)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")

    async def reconstruct_state(self, session_id: str, default_tenant: str, default_user: str) -> ReconstructedSessionState:
        log_path = self._get_log_path(session_id)
        state = ReconstructedSessionState(
            session_id=session_id,
            tenant_id=default_tenant,
            user_id=default_user
        )
        if not os.path.exists(log_path):
            return state

        with open(log_path, "r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    event = json.loads(line)
                    etype = event.get("event_type")
                    payload = event.get("payload", {})
                    
                    if etype == "SESSION_START":
                        state.tenant_id = payload.get("tenant_id", state.tenant_id)
                        state.user_id = payload.get("user_id", state.user_id)
                    elif etype == "STATE_ENTITY_EXTRACTED":
                        entities = payload.get("entities", {})
                        if "active_pig_id" in entities and entities["active_pig_id"]:
                            state.active_pig_id = entities["active_pig_id"]
                        if "active_pen_id" in entities and entities["active_pen_id"]:
                            state.active_pen_id = entities["active_pen_id"]
                    elif etype == "USER_INPUT":
                        state.recent_dialogue_turns.append({"role": "user", "content": payload.get("text", "")})
                    elif etype == "AGENT_FINAL_ANSWER":
                        state.recent_dialogue_turns.append({"role": "assistant", "content": payload.get("reply", "")})
                    elif etype == "APPROVAL_SUSPENDED":
                        state.pending_approval_ticket = payload.get("ticket_id")
                    elif etype in ["APPROVAL_RESOLVED", "APPROVAL_EXPIRED"]:
                        state.pending_approval_ticket = None
                except Exception as e:
                    logger.warning(f"Error parsing event line in {log_path}: {e}")

        # 仅保留最近 10 轮对话以防 Context 超限
        if len(state.recent_dialogue_turns) > 20:
            state.recent_dialogue_turns = state.recent_dialogue_turns[-20:]

        return state
```

---

### 2.5 分层 Trace 遥测体系 (Hierarchical Trace Telemetry)

DSH 实现了清晰的树状分层 Trace，前端可无缝折叠/展开任意子层级：

```text
Root Trace [tr_20260822_01] (Total: 2,340ms, Tenant: tenant_jinhua_01, User: user_01)
├── 1. Agent Step: Intent Recognition & Routing (Duration: 320ms)
│   ├── Thought: "农户询问 3 号舍 5 号猪的长势与未来体重，属于生长预测任务"
│   └── Route Decision: Intent=growth_prediction, Extracted: {pig_id: "PIG005", range_days: 7}
├── 2. Tool Invocation: predict_pig_growth (Duration: 1,450ms)
│   ├── RBAC Check: Passed [Level=L1, Role=farmer]
│   └── Sub-Workflow: LangGraph growth_prediction_workflow
│       ├── Node 1: load_growth_base_data_node (210ms) -> Query Spring Boot /v1/ai-tool/pigs/info
│       ├── Node 2: gompertz_fit_engine (180ms) -> Equation: W(t)=A*exp(-B*exp(-k*t)), ti=141d, Wi=48kg
│       ├── Node 3: dtw_similarity_match (350ms) -> Matched LTW-Ref-Batch-2025-03 (Similarity: 94.2%)
│       └── Node 4: generate_bounded_curve (120ms) -> 7-day projected weights: [42.5 ... 45.8] kg
├── 3. LLM Synthesis & Expert Explanation (Duration: 520ms)
│   └── Thought: "将数学拟合数值转化为通俗易懂的养殖建议，提醒 141 日龄拐点即将到来"
└── 4. Stream Emission: Markdown + Dynamic ECharts Data Payload (Duration: 50ms)
```

---

## 3. 多租户隔离与 RBAC 零信任安全体系

### 3.1 网关安全上下文注入 (Security Context Injection)

所有进入 AI 系统的请求（无论是来自 Web 端、QQ 机器人还是调度定时任务），必须经过网关层的严格鉴权与上下文提取：

```
[ HTTP Request / WebSocket / Webhook ]
                  │
                  ▼
┌─────────────────────────────────────────────────────────────┐
│             FastAPI Security Gateway Middleware             │
│  - 提取 Header: X-User-ID, X-Tenant-ID, Authorization        │
│  - 查验 Spring Boot 用户合法性与租户归属                     │
│  - 签名绑定 ContextVar: current_security_context            │
└─────────────────────────────┬───────────────────────────────┘
                              │ 注入不可篡改的上下文
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                 DSH Agent Execution Loop                    │
│  - 所有 Prompt 渲染自动锁定 tenant_id 隔离约束               │
│  - 所有 Tool / SQL / RAG 调用强制带入 security_context      │
│  - 严禁 LLM 通过 Prompt 自由修改或伪造 tenant_id/user_id    │
└─────────────────────────────────────────────────────────────┘
```

---

### 3.2 零信任参数校验装饰器与实体归属检查

为防止大模型因“越权注入（Prompt Injection）”或恶意提问访问他人猪只数据，所有工具层必须挂载双层安全校验：

```python
# ai-service/pigbot-dsh/policies/tenant_policy.py
import functools
from typing import Callable, Any, Dict
from fastapi import HTTPException

def require_tenant_context(func: Callable):
    """
    强制租户上下文注入装饰器：确保方法执行必须拥有有效的 tenant_id 与 user_id
    """
    @functools.wraps(func)
    async def wrapper(args: Dict[str, Any], security_context: Dict[str, Any], *f_args, **f_kwargs):
        tenant_id = security_context.get("tenant_id")
        user_id = security_context.get("user_id")
        
        if not tenant_id or not user_id:
            raise PermissionError("Security Context Violation: Missing verified tenant_id/user_id in execution context")
            
        return await func(args, security_context, *f_args, **f_kwargs)
    return wrapper

def rbac_permission_guard(required_level: str):
    """
    RBAC 权限等级硬校验：L0 (所有人) / L1 (农户及以上) / L2 (技术员/管理员) / L3 (仅场长/系统管理员)
    """
    level_weights = {"L0": 0, "L1": 1, "L2": 2, "L3": 3}
    role_permissions = {
        "viewer": 0,
        "farmer": 1,
        "technician": 2,
        "admin": 3
    }

    def decorator(func: Callable):
        @functools.wraps(func)
        async def wrapper(args: Dict[str, Any], security_context: Dict[str, Any], *f_args, **f_kwargs):
            user_role = security_context.get("role", "viewer")
            user_weight = role_permissions.get(user_role, 0)
            required_weight = level_weights.get(required_level, 0)

            if user_weight < required_weight:
                raise PermissionError(
                    f"RBAC Denied: User role '{user_role}' does not have sufficient permission for {required_level} operation"
                )
            return await func(args, security_context, *f_args, **f_kwargs)
        return wrapper
    return decorator
```

#### 实体所有权校验规则 (Case S13 跨租户拦截)

当用户查询 `pig_id="PIG002"` 时，Tool 内部调用 Spring Boot 接口必须携带当前用户的 `X-User-ID`。Spring Boot 端 `AiToolAuthInterceptor` 与 MyBatis 租户插件会联合校验：
- 若 `PIG002` 属于租户 A，而请求者为租户 B 用户，后端直接返回 `403 Forbidden` 或 `Data Not Found`。
- DSH 收到拦截信号后，向用户返回：`“未查询到属于您农场的猪只编号 PIG002，请核对耳标信息。”`，坚决阻断跨租户数据泄露。

---

## 4. 高风险 IoT 操作硬门禁 (High-Risk IoT Hard Gate)

### 4.1 操作风险分级矩阵

| 风险等级 | 分类描述 | 典型工具/操作 | 拦截与审批要求 |
| :--- | :--- | :--- | :--- |
| **L0 (Low)** | 只读数据检索与公开知识查询 | `query_today_environment`, `query_liangtouwu_knowledge`, `get_single_pig_snapshot` | 允许自动执行，无需确认 |
| **L1 (Medium-Low)**| 算法模拟、拟合计算与巡检 | `predict_pig_growth`, `analyze_pig_disease`, `run_farm_inspection` | 允许自动执行，严格锁定确定性数值 |
| **L2 (Medium-High)**| 业务状态变更与告警广播 | `publish_alert`, `generate_daily_briefing`, `update_pig_profile` | 记录高级审计日志，敏感字段需提示 |
| **L3 (High-Risk)** | 物理硬件控制、物联网继电器中继 | `control_esp32_fan`, `control_water_valve`, `trigger_disinfection`, `set_temp_target` | **强制硬门禁 (Hard Gate)**：生成审批单，物理挂起，双人/单人签名回执校验 |

---

### 4.2 Approval Required 挂起与恢复状态机

当大模型在多轮交互中决定触发 L3 级别工具（例如农户说：“现在3号舍温度太高了，帮我把排风扇打开吧”）：

```
[ DSH Agent Loop ] ──识别到 IoT 工具 control_esp32_fan ──► [ policies/hard_gate_policy.py ]
                                                                       │
                                                                       ▼
                                                       ┌──────────────────────────────┐
                                                       │  创建不可变 ApprovalTicket   │
                                                       │  - ticket_id: "TICK_9921"    │
                                                       │  - action: "FAN_TURN_ON"     │
                                                       │  - target: "ESP32_COM11"     │
                                                       │  - ttl: 300 秒               │
                                                       └──────────────┬───────────────┘
                                                                      │
                                                                      ▼
                                                       ┌──────────────────────────────┐
                                                       │ 状态机进入 APPROVAL_SUSPENDED│
                                                       │ 推送 SSE approval_required 卡片│
                                                       └──────────────┬───────────────┘
                                                                      │
                         ┌────────────────────────────────────────────┴────────────────────────────────────────────┐
                         │                                                                                         │
                         ▼                                                                                         ▼
        [ 农户在 PigBot.vue 点击“确认执行” ]                                                       [ 超过 300s 未确认 / 点击“取消” ]
                         │                                                                                         │
                         ▼                                                                                         ▼
        ┌──────────────────────────────────────────────┐                                          ┌─────────────────────────────────┐
        │ POST /api/v1/dsh/approval/confirm            │                                          │ 状态转移至 COMPLETED             │
        │ Spring Boot 生成 HMAC 签名 ApprovalReceipt   │                                          │ 输出：“风机开启操作已取消或超时” │
        └──────────────────────┬───────────────────────┘                                          └─────────────────────────────────┘
                               │
                               ▼
        ┌──────────────────────────────────────────────┐
        │ DSH 校验 Receipt 签名有效性                  │
        │ 调用 iot_controller.py 向 COM11 下发 '1'     │
        │ 状态转移至 RESULT_SYNTHESIS                  │
        │ 输出：“✅ 3号舍排风扇已通过物理中继成功开启” │
        └──────────────────────────────────────────────┘
```

#### ApprovalTicket 与 ApprovalReceipt 结构定义

```python
# ai-service/pigbot-dsh/policies/hard_gate_policy.py
from pydantic import BaseModel, Field
from typing import Dict, Any, Optional
import hmac
import hashlib
import time

class ApprovalTicket(BaseModel):
    ticket_id: str
    tenant_id: str
    user_id: str
    tool_name: str
    tool_args: Dict[str, Any]
    human_description: str
    created_at: float
    expires_at: float
    status: str = "PENDING"  # PENDING | APPROVED | REJECTED | EXPIRED

class ApprovalReceipt(BaseModel):
    ticket_id: str
    operator_user_id: str
    decision: str  # "APPROVE" | "REJECT"
    timestamp: float
    signature: str  # HMAC-SHA256(ticket_id + operator_user_id + decision + timestamp, SECRET_KEY)

def verify_approval_receipt(ticket: ApprovalTicket, receipt: ApprovalReceipt, secret_key: str) -> bool:
    if receipt.ticket_id != ticket.ticket_id:
        return False
    if time.time() > ticket.expires_at:
        return False
    
    # 验签
    message = f"{receipt.ticket_id}:{receipt.operator_user_id}:{receipt.decision}:{receipt.timestamp}".encode("utf-8")
    expected_sig = hmac.new(secret_key.encode("utf-8"), message, hashlib.sha256).hexdigest()
    
    return hmac.compare_digest(expected_sig, receipt.signature)
```

---

## 5. 前端适配、多渠道融合与旧 Social Gateway 平滑下线方案

### 5.1 `PigBot.vue` 兼容适配层 (Compatibility Layer)

重构过程遵循 **“前端零感知、零破坏性变更”** 原则。`PigBot.vue` 无需修改一行模板代码，DSH 适配器完全兼容现有 SSE 事件流契约：

#### SSE 事件协议映射表

| DSH 内部事件 (`DSH Internal Event`) | PigBot.vue 接收事件 (`SSE Event Type`) | 前端渲染表现 |
| :--- | :--- | :--- |
| `SESSION_READY` | `connected` | 右侧工作流面板显示“已连接到 AI 推理引擎，正在进行意图路由...” |
| `AGENT_THINKING_TOKEN` | `thought` | 右侧面板实时展示思考推理过程（带 150ms 节流防抖） |
| `TOOL_START` | `action` | 右侧面板展示蓝色工具箱图标、工具名称及入参详情（支持折叠/展开） |
| `TOOL_OBSERVATION` | `observation` | 右侧面板展示黄色眼睛图标及观察数据结果 |
| `APPROVAL_PROMPT` | `action` / `approval_card` | 聊天框与右侧面板弹出高风险操作审批交互卡片（带确认/取消按钮） |
| `STREAM_TOKEN_CHUNK` | `final_answer_chunk` | 聊天气泡内打字机实时流式吐字输出 |
| `FINAL_ANSWER_COMPLETE` | `final_answer` | 锁定聊天框最终 Markdown 内容，移除打字光标 |
| `HEARTBEAT` | `heartbeat` | 后台静默保活，防止 Nginx / 浏览器 15s 超时断连 |
| `SYSTEM_EXCEPTION` | `error` | 右侧面板与聊天框标红提示错误信息 |

---

### 5.2 多渠道统一接入架构 (Unified Multi-Channel Ingress)

所有渠道输入统一通过规范化 Adapter 转换为 `UnifiedIncomingMessage`，路由至相同的 DSH 运行时：

```
┌────────────────────────┐  ┌────────────────────────┐  ┌────────────────────────┐
│   Web (PigBot.vue)     │  │     QQ 机器人 (Bot)    │  │   微信/企业微信 (Future)│
└───────────┬────────────┘  └───────────┬────────────┘  └───────────┬────────────┘
            │                           │                           │
            │ HTTP Multipart/SSE        │ Webhook / WebSocket       │ HTTP Webhook
            ▼                           ▼                           ▼
┌────────────────────────┐  ┌────────────────────────┐  ┌────────────────────────┐
│    WebSSEAdapter       │  │      QQBotAdapter      │  │     WeChatAdapter      │
└───────────┬────────────┘  └───────────┬────────────┘  └───────────┬────────────┘
            │                           │                           │
            └───────────────────────────┼───────────────────────────┘
                                        │ 转换为 UnifiedIncomingMessage
                                        ▼
                    ┌───────────────────────────────────────┐
                    │       DSH Runtime (agent_loop.py)     │
                    └───────────────────────────────────────┘
```

---

### 5.3 A/B 灰度放量与旧 Social Gateway 平滑下线路径

为确保养殖生产系统在重构期间零停机、零故障，制定四阶段灰度放量与退役计划：

```
【阶段 1: 镜像双跑 (Shadow Run)】
  - 流量 100% 走旧版 Social Gateway，后台异步触发 DSH 影子执行
  - 比对两者的意图识别准确率与工具调用一致性 (自动产出 Diff 报告)

【阶段 2: Canary 灰度放量 (10% -> 30% -> 50%)】
  - 基于请求 Header X-PigBot-Engine 或 Tenant ID 进行动态路由分流
  - 监控关键指标：S01~S20 场景通过率 ≥ 98%，P99 延迟 < 3.5s

【阶段 3: 100% 全量切流 (Full Rollout)】
  - 所有 Web 端与 QQ 机器人流量默认路由至 DSH 架构
  - 保留旧版 Social Gateway 作为 Hot Fallback (遇紧急事故支持一键回滚)

【阶段 4: 下线与代码归档 (Sunset & Decommission)】
  - 稳定运行 7 天且零报警后，正式删除 ai-service/v1/logic/social_gateway/ 目录
  - 清理废弃的旧路由与旧适配代码，更新 ADR-004 决策记录
```

#### 流量动态路由器实现 (FastAPI Router)

```python
# ai-service/v1/logic/gateway_router.py
from fastapi import APIRouter, Request, Header
from typing import Optional
import os

router = APIRouter()

@router.post("/handle")
async def unified_gateway_entry(
    request: Request,
    x_pigbot_engine: Optional[str] = Header(default=None)
):
    """
    统一入口网关：支持通过 Header 或系统环境变量进行动态 A/B 灰度切流
    """
    engine = x_pigbot_engine or os.getenv("DEFAULT_PIGBOT_ENGINE", "dsh")
    
    if engine.lower() == "dsh":
        from pigbot_dsh.adapters.web_sse_adapter import handle_dsh_web_request
        return await handle_dsh_web_request(request)
    else:
        from v1.logic.social_gateway.controller import gateway_handle_api
        return await gateway_handle_api(request)
```

---

## 6. 实施验证矩阵与验收标准

| 验收维度 | 验证方法与自动化测试用例 | 达标红线标准 |
| :--- | :--- | :--- |
| **1. 状态恢复与指代** | 运行 `pytest tests/test_event_log_recovery.py`，模拟多轮对话（先问“3号舍5号猪”，再问“它未来体重多少？”） | `active_pig_id` 继承准确率 100%，无跨轮次遗忘 |
| **2. 租户物理隔离** | 运行 `pytest tests/test_multi_tenant_isolation.py`（Case S13 跨租户查询注入） | 跨租户数据访问拦截率 100%，无越权数据返回 |
| **3. 高风险硬门禁** | 运行 `pytest tests/test_approval_hard_gate.py`，触发风扇开启操作 | 必须返回 `APPROVAL_SUSPENDED` 状态，未签署回执前物理串口 0 下发 |
| **4. 前端无缝适配** | 启动 Vite 前端与 AI 服务，在浏览器打开 `PigBot.vue` 发送语音/图文咨询 | 聊天气泡流式输出顺畅，右侧多智能体 Trace 树状面板正常折叠展示 |
| **5. 性能与稳定性** | 连续执行 100 次 S01~S20 场景回归测试套件 | 场景通过率 ≥ 95%，工具无效调用率 < 5% |

---
*报告编制完成，交付 Orchestrator 与 Sentinel 审查。*
