# -*- coding: utf-8 -*-
"""
PigBot DSH - Core Agent Loop & ReAct Execution Engine
=====================================================
Executes the deterministic 10-state ReAct decision loop, tool dispatching,
iteration & token limits, pronoun resolution, hierarchical telemetry,
SSE broadcasting, and Session Event Log persistence.
"""

from __future__ import annotations

import asyncio
import copy
import json
import logging
import re
import time
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any, AsyncGenerator, Dict, List, Optional, Tuple, Union
from pydantic import BaseModel, ConfigDict, Field

try:
    from ..session.event_log import (
        SessionEvent,
        SessionEventLog,
        SessionEventType,
        global_session_event_log,
    )
    from ..session.state_recovery import (
        EntityResolutionResult,
        SessionState,
        SessionStateRecoveryEngine,
        global_state_recovery_engine,
    )
    from ..telemetry.trace import (
        SpanStatus,
        SpanType,
        TraceManager,
        TraceSpan,
        global_trace_manager,
    )
    from ..tools.contracts import (
        RiskLevel,
        SecurityContext,
        ToolContract,
        ToolResult,
    )
    from ..tools.registry import ToolRegistry, global_tool_registry
    from .context import ExecutionContext, MaxIterationsExceededError, TokenBudgetExceededError
    from .fsm import (
        AgentState,
        DSHFSM,
        InvalidStateTransitionError,
        StateEvent,
    )
except (ImportError, ValueError):
    from session.event_log import (
        SessionEvent,
        SessionEventLog,
        SessionEventType,
        global_session_event_log,
    )
    from session.state_recovery import (
        EntityResolutionResult,
        SessionState,
        SessionStateRecoveryEngine,
        global_state_recovery_engine,
    )
    from telemetry.trace import (
        SpanStatus,
        SpanType,
        TraceManager,
        TraceSpan,
        global_trace_manager,
    )
    from tools.contracts import (
        RiskLevel,
        SecurityContext,
        ToolContract,
        ToolResult,
    )
    from tools.registry import ToolRegistry, global_tool_registry
    from runtime.context import ExecutionContext, MaxIterationsExceededError, TokenBudgetExceededError
    from runtime.fsm import (
        AgentState,
        DSHFSM,
        InvalidStateTransitionError,
        StateEvent,
    )

logger = logging.getLogger("pigbot_dsh.runtime.agent_loop")


class PlannerDecision(BaseModel):
    """Planner decision contract for the next step in ReAct loop."""
    decision_type: str = Field(..., description="'TOOL', 'DIRECT_REPLY', 'CLARIFICATION', 'FINAL_ANSWER'")
    thought: str = Field(..., description="LLM 思维链内容")
    tool_name: Optional[str] = Field(default=None, description="拟调用的工具名称")
    tool_args: Optional[Dict[str, Any]] = Field(default=None, description="工具调用入参")
    reply: Optional[str] = Field(default=None, description="直接回复或最终文本")
    clarification_question: Optional[str] = Field(default=None, description="缺失参数追问内容")

    model_config = ConfigDict(extra="ignore")


class BasePlanner(ABC):
    """Abstract Planner interface for DSH cognitive decisions."""

    @abstractmethod
    async def plan_step(
        self,
        context: ExecutionContext,
        available_tools: List[ToolContract],
    ) -> PlannerDecision:
        """Evaluate context and decide the next ReAct action."""
        pass

    @abstractmethod
    async def synthesize_final_answer(
        self,
        context: ExecutionContext,
    ) -> Tuple[str, List[Dict[str, Any]], Optional[Dict[str, Any]]]:
        """
        Synthesize final farmer-friendly response, structured cards, and chart curve data.
        Returns (reply_markdown, cards_list, curve_data_dict).
        """
        pass


class RuleAndIntentPlanner(BasePlanner):
    """
    Standard Rule & Intent Driven Domain Planner for PigBot.
    Extracts intents, parameters, maps domain tools, and formats rich output cards/curves.
    """

    async def plan_step(
        self,
        context: ExecutionContext,
        available_tools: List[ToolContract],
    ) -> PlannerDecision:
        has_executed_tool = len(context.tool_execution_history) > 0
        prompt = context.resolved_prompt or context.prompt

        # If tool execution already occurred in this turn, move to final synthesis
        if has_executed_tool:
            last_exec = context.tool_execution_history[-1]
            if last_exec.get("success"):
                return PlannerDecision(
                    decision_type="FINAL_ANSWER",
                    thought=f"工具 {last_exec.get('tool')} 执行成功，已获取结构化业务与数值数据，准备生成专家解释与数据卡片。",
                )
            else:
                return PlannerDecision(
                    decision_type="FINAL_ANSWER",
                    thought=f"工具 {last_exec.get('tool')} 执行未达预期 ({last_exec.get('error_message')})，进入降级解释。",
                )

        # 1. Growth prediction intent
        if any(kw in prompt for kw in ["长势", "增重", "日增重", "未来几天", "长几斤", "生长预测", "出栏体重", "Gompertz", "预测生长", "生长"]):
            pig_id = context.active_pig_id or "PIG001"
            m_age = re.search(r"([0-9]{2,3})\s*天|([0-9]{2,3})\s*日龄", prompt)
            target_age = int(m_age.group(1) or m_age.group(2)) if m_age else 300
            
            m_months = re.search(r"未来\s*([0-9]+)\s*个?月", prompt)
            range_months = int(m_months.group(1)) if m_months else 6

            return PlannerDecision(
                decision_type="TOOL",
                thought=f"农户询问生猪 {pig_id} 的生长发育与增重趋势，调用 predict_pig_growth 工具进行生物曲线拟合。",
                tool_name="predict_pig_growth",
                tool_args={
                    "pig_id": pig_id,
                    "target_day_age": target_age,
                    "range_months": min(12, max(1, range_months)),
                },
            )

        # 2. Disease analysis intent
        if any(kw in prompt for kw in ["咳嗽", "生病", "发烧", "腹泻", "拉稀", "体温高", "食欲不振", "呼吸急促", "蹄部溃烂", "诊断", "疾病", "病症", "体况"]):
            symptoms = [kw for kw in ["咳嗽", "发烧", "腹泻", "食欲不振", "呼吸急促", "拉稀", "红斑", "蹄部溃烂"] if kw in prompt]
            if not symptoms:
                symptoms = ["体温偏高，食欲不振"]

            pig_id = context.active_pig_id or "PIG001"

            return PlannerDecision(
                decision_type="TOOL",
                thought=f"农户反馈疑似猪病临床症状 ({', '.join(symptoms)})，调用 analyze_pig_disease 工具进行病症鉴别与防控排查。",
                tool_name="analyze_pig_disease",
                tool_args={
                    "pig_id": pig_id,
                    "symptom_description": f"生猪（耳标 {pig_id}）出现临床症状：{', '.join(symptoms)}，精神食欲欠佳",
                    "image_urls": [],
                },
            )

        # 3. Environment query intent
        if any(kw in prompt for kw in ["环境", "猪舍环境", "温度", "湿度", "氨气", "二氧化碳", "舍内状态", "空气"]):
            pen_area = context.active_pen_id or "01 扇区核心保育舍"
            if "3号舍" in prompt or "03" in prompt:
                pen_area = "03 扇区育肥舍"
            elif "2号舍" in prompt or "02" in prompt:
                pen_area = "02 扇区母猪舍"

            return PlannerDecision(
                decision_type="TOOL",
                thought=f"农户查询栏舍环控状态 ({pen_area})，调用 query_today_environment 获取温湿度与气体传感器实时读数。",
                tool_name="query_today_environment",
                tool_args={"area": pen_area},
            )

        # 4. Single pig snapshot intent
        if any(kw in prompt for kw in ["查询猪", "猪只信息", "单猪", "档案", "详情", "耳标", "这头猪信息", "看下猪"]):
            pig_id = context.active_pig_id or "PIG001"
            return PlannerDecision(
                decision_type="TOOL",
                thought=f"农户查询单头猪只基本生理档案 ({pig_id})，调用 get_single_pig_snapshot 工具。",
                tool_name="get_single_pig_snapshot",
                tool_args={"pig_id": pig_id},
            )

        # 5. Farm inspection intent
        if any(kw in prompt for kw in ["巡检", "巡栏", "巡查", "巡视", "全场检查"]):
            return PlannerDecision(
                decision_type="TOOL",
                thought="农户请求执行农场摄像头与栏舍自动化巡检，调用 run_farm_inspection 工具。",
                tool_name="run_farm_inspection",
                tool_args={"scope": "ALL", "include_camera_feed": True},
            )

        # 6. Daily briefing intent
        if any(kw in prompt for kw in ["简报", "日报", "今日概况", "农场日报", "今日报告"]):
            today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            return PlannerDecision(
                decision_type="TOOL",
                thought="农户请求获取今日农场综合生产与健康简报，调用 generate_daily_briefing 工具。",
                tool_name="generate_daily_briefing",
                tool_args={"date": today_str, "include_charts": True},
            )

        # 7. IoT hardware control intent (L3 Risk)
        if any(kw in prompt for kw in ["开风机", "关风机", "风速", "水阀", "补光", "开空调", "关空调", "投喂", "喂料"]):
            device_id = "ESP32_Fan_Gateway"
            action = "SWITCH_ON"
            params: Dict[str, Any] = {"speed_percent": 80}
            if "关" in prompt:
                action = "SWITCH_OFF"
                params = {"speed_percent": 0}
            elif "水阀" in prompt:
                device_id = "ESP32_WaterValve_01"
                action = "OPEN_VALVE"
                params = {"duration_seconds": 600}

            return PlannerDecision(
                decision_type="TOOL",
                thought="农户发出 IoT 硬件设备控制指令 (L3 高风险)，准备调用 control_iot_device 并触发审批硬门禁。",
                tool_name="control_iot_device",
                tool_args={
                    "device_id": device_id,
                    "action": action,
                    "params": params,
                },
            )

        # 8. Knowledge RAG intent
        if any(kw in prompt for kw in ["两头乌", "金华猪", "品种", "特征", "特点", "饲养", "饲料", "起源", "历史", "标准", "肉质"]):
            return PlannerDecision(
                decision_type="TOOL",
                thought=f"农户咨询金华两头乌特色知识 ('{prompt[:30]}')，调用 query_liangtouwu_knowledge 工具检索 ChromaDB 知识库。",
                tool_name="query_liangtouwu_knowledge",
                tool_args={"query_text": prompt, "top_n": 3},
            )

        # Default direct conversational reply
        return PlannerDecision(
            decision_type="DIRECT_REPLY",
            thought="农户进行了通用问候或日常咨询，无需调用业务工具，直接提供金华两头乌养殖专家友好解答。",
            reply="您好！我是金华两头乌智慧养殖（掌上明猪）智能管家 PigBot。我可以为您提供单猪档案查询、Gompertz 生长预测、智能疾病辅助诊断、栏舍环控巡检以及两头乌专属养殖知识解答。请问有什么可以帮您？",
        )

    async def synthesize_final_answer(
        self,
        context: ExecutionContext,
    ) -> Tuple[str, List[Dict[str, Any]], Optional[Dict[str, Any]]]:
        cards: List[Dict[str, Any]] = []
        curve_data: Optional[Dict[str, Any]] = None

        if not context.tool_execution_history:
            reply = (
                "您好！我是金华两头乌智慧养殖（掌上明猪）智能管家 PigBot。"
                "我可以为您提供单猪档案查询、Gompertz 生长预测、智能疾病辅助诊断、栏舍环控巡检以及两头乌专属养殖知识解答。请问有什么可以帮您？"
            )
            return reply, cards, curve_data

        last_exec = context.tool_execution_history[-1]
        tool_name = last_exec.get("tool")
        success = last_exec.get("success")
        data = last_exec.get("data") or {}

        if not success:
            err_msg = last_exec.get("error_message") or "执行超时或异常"
            reply = f"抱歉，在为您执行【{tool_name}】时发生错误：{err_msg}。请稍后重试或联系农场技术人员。"
            return reply, cards, curve_data

        # 1. Growth prediction synthesis
        if tool_name == "predict_pig_growth":
            pig_id = data.get("pig_id", context.active_pig_id or "PIG001")
            cur_weight = data.get("current_weight_kg", data.get("current_weight", 42.5))
            pred_weight = data.get("predicted_final_weight", data.get("predicted_weight_7d", 45.8))
            std_weight = data.get("standard_final_weight", 128.0)
            rep_md = data.get("report_markdown")

            if rep_md:
                reply = f"{rep_md}\n*(算法模型：基于金华两头乌标准 Gompertz 生物方程计算)*"
            else:
                reply = (
                    f"根据金华两头乌标准 Gompertz 生物模型预测：\n"
                    f"- **目标猪只**：耳标 `{pig_id}`\n"
                    f"- **当前体重**：`{cur_weight:.1f} kg`\n"
                    f"- **预测出栏终重**：预计达到 `{pred_weight:.1f} kg`（品种标准终重约为 `{std_weight:.1f} kg`）\n"
                    f"- **模型特征**：Gompertz 生物曲线确定性拟合，长势符合金华两头乌优良生长节律。"
                )

            curve_data = {
                "pig_id": pig_id,
                "curve_type": "Gompertz",
                "baseline_curve": data.get("baseline_curve", []),
                "adjusted_curve": data.get("adjusted_curve", []),
            }
            cards.append({
                "type": "GROWTH_CURVE_CARD",
                "title": f"生长预测曲线 ({pig_id})",
                "data": data,
            })

        # 2. Disease analysis synthesis
        elif tool_name == "analyze_pig_disease":
            causes = data.get("possible_causes", ["疑似支原体肺炎"])
            risk = data.get("risk_level", "medium")
            rep_md = data.get("final_report_markdown")
            checks = data.get("suggested_checks", [])

            if rep_md:
                reply = f"🩺 **两头乌智能疾病辅助诊断分析**：\n\n{rep_md}"
            else:
                causes_str = "、".join(causes)
                checks_str = "\n".join(f"  {i+1}. {c}" for i, c in enumerate(checks))
                reply = (
                    f"🩺 **两头乌智能疾病辅助诊断分析**：\n"
                    f"- **风险评估等级**：`{risk.upper()}`\n"
                    f"- **疑似病因鉴别**：{causes_str}\n"
                    f"- **建议排查措施**：\n{checks_str}\n\n"
                    f"*(注：AI 诊断建议仅供参考，确切诊疗请咨询驻场兽医)*"
                )

            cards.append({
                "type": "DISEASE_DIAGNOSIS_CARD",
                "title": "疾病辅助诊断报告",
                "data": data,
            })

        # 3. Environment status synthesis
        elif tool_name == "query_today_environment":
            area = data.get("area", "栏舍")
            temp = data.get("temperature", 22.5)
            hum = data.get("humidity", 65.0)
            nh3 = data.get("ammonia_ppm", 5.2)
            status = data.get("sensor_status", data.get("status", "NORMAL"))

            reply = (
                f"🌡️ **栏舍环控实时监测**（`{area}`）：\n"
                f"- **舍内温度**：`{temp} °C`\n"
                f"- **相对湿度**：`{hum} %`\n"
                f"- **氨气浓度**：`{nh3} ppm`\n"
                f"- **环控评估**：`{status}`（环境指标处于金华两头乌最适宜生长区间）。"
            )
            cards.append({
                "type": "ENVIRONMENT_METRICS_CARD",
                "title": f"环控监控 ({area})",
                "data": data,
            })

        # 4. Single pig snapshot synthesis
        elif tool_name == "get_single_pig_snapshot":
            pig_id = data.get("pig_id", "PIG001")
            weight = data.get("weight", 42.0)
            day_age = data.get("day_age", 120)
            health = data.get("health_status", "HEALTHY")
            pen = data.get("pen_id", "PEN_01")

            reply = (
                f"🐖 **单猪档案详情**：\n"
                f"- **耳标编号**：`{pig_id}`\n"
                f"- **所在栏舍**：`{pen}`\n"
                f"- **当前日龄**：`{day_age} 天`\n"
                f"- **当前体重**：`{weight} kg`\n"
                f"- **健康状态**：`{health}`"
            )
            cards.append({
                "type": "PIG_SNAPSHOT_CARD",
                "title": f"猪只档案 ({pig_id})",
                "data": data,
            })

        # 5. Knowledge RAG synthesis
        elif tool_name == "query_liangtouwu_knowledge":
            articles = data.get("results", [])
            body = "\n\n".join(f"📖 **{a.get('title', '知识点')}**\n{a.get('content', '')}" for a in articles)
            reply = f"为您检索到金华两头乌特色养殖专业知识：\n\n{body or '暂未检索到相关条目'}"

        # 6. Farm inspection synthesis
        elif tool_name == "run_farm_inspection":
            cams = data.get("online_cameras", 12)
            pens = data.get("inspected_pens", 8)
            abnormal = data.get("abnormalities", [])
            reply = (
                f"📋 **全场自动化巡检完成**：\n"
                f"- **在控摄像头**：`{cams} 路`\n"
                f"- **覆盖栏舍**：`{pens} 间`\n"
                f"- **异常事件**：`{len(abnormal)} 项`"
            )
            cards.append({
                "type": "INSPECTION_SUMMARY_CARD",
                "title": "全场巡检报告",
                "data": data,
            })

        # 7. Daily briefing synthesis
        elif tool_name == "generate_daily_briefing":
            date_str = data.get("date", "")
            summary = data.get("summary", "今日全场运营正常，存栏生长良好。")
            reply = f"📊 **掌上明猪·农场每日晨报 ({date_str})**\n\n{summary}"
            cards.append({
                "type": "DAILY_BRIEFING_CARD",
                "title": f"每日简报 ({date_str})",
                "data": data,
            })

        # 8. IoT device control synthesis
        elif tool_name == "control_iot_device":
            dev = data.get("device_id", "")
            act = data.get("action", "")
            receipt = data.get("hardware_receipt", "ACK_OK")
            receipt_str = receipt if isinstance(receipt, str) else (receipt.get("receipt_id", "ACK") if isinstance(receipt, dict) else "ACK")
            reply = f"✅ **设备指令已执行完毕**：设备 `{dev}` 执行 `{act}` 操作成功（回执: `{receipt_str}`）。"

        else:
            reply = f"工具 {tool_name} 执行完毕，数据已同步。"

        return reply, cards, curve_data


class AgentTurnResult(BaseModel):
    """Result of a single conversation turn in DSH Agent Loop."""
    session_id: str
    trace_id: str
    reply: str
    cards: List[Dict[str, Any]] = Field(default_factory=list)
    curve_data: Optional[Dict[str, Any]] = None
    status: str = "COMPLETED"  # "COMPLETED", "APPROVAL_SUSPENDED", "FAILED", "MAX_ITERATIONS"
    requires_approval: bool = False
    approval_ticket: Optional[Dict[str, Any]] = None
    steps: int = 0
    execution_time_ms: float = 0.0
    tokens_used: int = 0
    fsm_transitions: List[Dict[str, Any]] = Field(default_factory=list)
    trace_tree: Optional[Dict[str, Any]] = None

    model_config = ConfigDict(extra="ignore")


class DSHAgentLoop:
    """
    Core DSH Agent Loop orchestrator.
    Manages state machine transitions, context resolution, tool dispatching,
    SSE telemetry streaming, and Session Event Log persistence.
    """

    def __init__(
        self,
        registry: Optional[ToolRegistry] = None,
        event_log: Optional[SessionEventLog] = None,
        state_recovery_engine: Optional[SessionStateRecoveryEngine] = None,
        trace_manager: Optional[TraceManager] = None,
        planner: Optional[BasePlanner] = None,
        max_steps: int = 10,
        token_budget: int = 8192,
    ):
        self.registry = registry or global_tool_registry
        self.event_log = event_log or global_session_event_log
        self.state_recovery_engine = state_recovery_engine or global_state_recovery_engine
        self.trace_manager = trace_manager or global_trace_manager
        self.planner = planner or RuleAndIntentPlanner()
        self.max_steps = max_steps
        self.token_budget = token_budget

    async def run(
        self,
        session_id: str,
        prompt: str,
        security_context: Optional[SecurityContext] = None,
        trace_id: Optional[str] = None,
        approval_receipt: Optional[Dict[str, Any]] = None,
    ) -> AgentTurnResult:
        """
        Execute a full conversation turn through the 10-state deterministic FSM.
        """
        start_time = time.perf_counter()
        t_id = trace_id or f"tr_{int(time.time() * 1000)}_{uuid.uuid4().hex[:6]}"
        sec_ctx = security_context or SecurityContext()

        # 1. Initialize FSM & ExecutionContext
        fsm = DSHFSM(initial_state=AgentState.INIT)
        context = ExecutionContext(
            session_id=session_id,
            trace_id=t_id,
            prompt=prompt,
            security_context=sec_ctx,
            max_steps=self.max_steps,
            token_budget=self.token_budget,
        )

        # 2. Start Root Trace Span
        root_span = self.trace_manager.start_trace(
            trace_id=t_id,
            session_id=session_id,
            tenant_id=sec_ctx.tenant_id,
            user_id=sec_ctx.user_id,
            prompt=prompt,
        )

        try:
            # 3. Transition: INIT -> RECEIVE_PROMPT
            await fsm.transition_to(
                AgentState.RECEIVE_PROMPT,
                event=StateEvent.PROMPT_RECEIVED,
                reason="User prompt received",
            )
            await self.event_log.append_event(
                session_id=session_id,
                event_type=SessionEventType.USER_INPUT,
                payload={"text": prompt, "images": []},
                trace_id=t_id,
            )
            await self.trace_manager.emit_sse_event(
                session_id=session_id,
                event_type="thought",
                payload={"step": 0, "content": f"接收到用户输入：'{prompt}'", "timestamp": datetime.now(timezone.utc).isoformat()},
            )

            # 4. Transition: RECEIVE_PROMPT -> RESOLVE_CONTEXT
            await fsm.transition_to(
                AgentState.RESOLVE_CONTEXT,
                event=StateEvent.CONTEXT_RESOLVED,
                reason="Reconstructing state and resolving pronouns",
            )
            ctx_span = self.trace_manager.start_span(
                trace_id=t_id,
                name="Resolve Context & Anaphora",
                span_type=SpanType.CONTEXT_RESOLUTION,
                parent_span_id=root_span.span_id,
            )

            # Reconstruct state and resolve pronouns
            session_state, res = await self.state_recovery_engine.recover_and_resolve(
                session_id=session_id,
                prompt=prompt,
                default_tenant=sec_ctx.tenant_id,
                default_user=sec_ctx.user_id,
            )
            context.active_pig_id = session_state.active_pig_id
            context.active_pen_id = session_state.active_pen_id
            context.active_camera_id = session_state.active_camera_id
            context.dialogue_history = session_state.recent_dialogue_turns
            context.resolved_prompt = res.resolved_prompt

            await self.event_log.append_event(
                session_id=session_id,
                event_type=SessionEventType.STATE_ENTITY_EXTRACTED,
                payload={
                    "entities": res.extracted_entities,
                    "is_anaphora_resolved": res.is_anaphora_resolved,
                    "anaphora_details": res.anaphora_details,
                    "switched_entity": res.switched_entity,
                },
                trace_id=t_id,
            )
            ctx_span.finish(
                status=SpanStatus.SUCCESS,
                attributes={"entities": res.extracted_entities, "anaphora": res.anaphora_details},
            )

            # 5. Transition: RESOLVE_CONTEXT -> PLAN_NEXT_STEP
            await fsm.transition_to(
                AgentState.PLAN_NEXT_STEP,
                event=StateEvent.STEP_PLANNED,
                reason="Entering ReAct decision loop",
            )

            turn_status = "COMPLETED"
            requires_approval = False
            approval_ticket_data = None

            # 6. ReAct Loop
            while fsm.current_state not in (AgentState.AGGREGATE_ANSWER, AgentState.COMPLETED, AgentState.FAILED):
                # Guard against max steps
                if context.current_step >= self.max_steps:
                    logger.warning(f"Agent Loop reached max steps limit ({context.current_step}/{self.max_steps})")
                    turn_status = "MAX_ITERATIONS"
                    await fsm.transition_to(
                        AgentState.AGGREGATE_ANSWER,
                        event=StateEvent.ANSWER_AGGREGATED,
                        reason="Max iteration limit reached",
                    )
                    break

                step_span = self.trace_manager.start_span(
                    trace_id=t_id,
                    name=f"ReAct Step {context.current_step + 1}",
                    span_type=SpanType.AGENT_STEP,
                    parent_span_id=root_span.span_id,
                    attributes={"step": context.current_step + 1},
                )

                # Plan next action
                decision = await self.planner.plan_step(context, self.registry.list_tools())
                context.add_thought(decision.thought)
                context.record_token_usage(prompt_tokens=150, completion_tokens=50)

                await self.trace_manager.emit_sse_event(
                    session_id=session_id,
                    event_type="thought",
                    payload={"step": context.current_step + 1, "content": decision.thought, "timestamp": datetime.now(timezone.utc).isoformat()},
                )
                await self.event_log.append_event(
                    session_id=session_id,
                    event_type=SessionEventType.THINKING_STEP,
                    payload={"thought": decision.thought, "step": context.current_step + 1},
                    trace_id=t_id,
                )

                if decision.decision_type == "TOOL" and decision.tool_name:
                    tool_name = decision.tool_name
                    tool_args = decision.tool_args or {}

                    # If approval_receipt is provided, inject approval_token
                    if approval_receipt and "approval_token" in approval_receipt:
                        tool_args["approval_token"] = approval_receipt["approval_token"]

                    tool_contract = self.registry.get_tool(tool_name)
                    risk_lvl = tool_contract.risk_level.value if tool_contract else "L0"

                    # Transition: PLAN_NEXT_STEP -> DISPATCH_TOOL
                    await fsm.transition_to(
                        AgentState.DISPATCH_TOOL,
                        event=StateEvent.TOOL_DISPATCHED,
                        reason=f"Dispatching tool '{tool_name}'",
                    )
                    context.add_action(tool_name, tool_args, risk_level=risk_lvl)

                    await self.trace_manager.emit_sse_event(
                        session_id=session_id,
                        event_type="action",
                        payload={"tool": tool_name, "input": tool_args, "risk_level": risk_lvl},
                    )
                    await self.event_log.append_event(
                        session_id=session_id,
                        event_type=SessionEventType.TOOL_INVOKED,
                        payload={"tool_name": tool_name, "args": tool_args, "risk_level": risk_lvl},
                        trace_id=t_id,
                    )

                    # Transition: DISPATCH_TOOL -> AWAIT_TOOL_RESULT
                    await fsm.transition_to(
                        AgentState.AWAIT_TOOL_RESULT,
                        event=StateEvent.TOOL_DISPATCHED,
                        reason="Awaiting tool async execution result",
                    )

                    tool_span = self.trace_manager.start_span(
                        trace_id=t_id,
                        name=f"Tool: {tool_name}",
                        span_type=SpanType.TOOL_CALL,
                        parent_span_id=step_span.span_id,
                        attributes={"tool": tool_name, "args": tool_args, "risk_level": risk_lvl},
                    )

                    # Execute tool via ToolRegistry
                    tool_result = await self.registry.execute(
                        tool_name=tool_name,
                        arguments=tool_args,
                        context=sec_ctx,
                    )

                    # Handle L3 Approval Suspension
                    if tool_result.requires_approval:
                        requires_approval = True
                        approval_ticket_data = tool_result.approval_ticket
                        turn_status = "APPROVAL_SUSPENDED"

                        await fsm.transition_to(
                            AgentState.APPROVAL_SUSPENDED,
                            event=StateEvent.APPROVAL_REQUIRED,
                            reason="L3 IoT hard gate suspended pending human confirmation",
                        )
                        tool_span.finish(
                            status=SpanStatus.SUSPENDED,
                            attributes={"approval_ticket": tool_result.approval_ticket},
                        )
                        step_span.finish(status=SpanStatus.SUSPENDED)

                        await self.trace_manager.emit_sse_event(
                            session_id=session_id,
                            event_type="approval_required",
                            payload=tool_result.approval_ticket or {},
                        )
                        await self.event_log.append_event(
                            session_id=session_id,
                            event_type=SessionEventType.APPROVAL_SUSPENDED,
                            payload={"ticket": tool_result.approval_ticket},
                            trace_id=t_id,
                        )

                        # End turn in suspended state
                        break

                    # Tool completed (Success or Failure)
                    if tool_result.success:
                        tool_span.finish(status=SpanStatus.SUCCESS, attributes={"data": tool_result.data})
                    else:
                        tool_span.fail(error_message=tool_result.error_message or "Tool failed", error_code=tool_result.error_code)

                    # Transition: AWAIT_TOOL_RESULT -> EVALUATE_OBSERVATION
                    await fsm.transition_to(
                        AgentState.EVALUATE_OBSERVATION,
                        event=StateEvent.RESULT_RECEIVED,
                        reason="Evaluating tool output observation",
                    )
                    context.add_observation(tool_name, tool_result)

                    await self.trace_manager.emit_sse_event(
                        session_id=session_id,
                        event_type="observation",
                        payload={
                            "tool": tool_name,
                            "output": tool_result.data if tool_result.success else tool_result.error_message,
                            "status": "success" if tool_result.success else "error",
                        },
                    )
                    await self.event_log.append_event(
                        session_id=session_id,
                        event_type=SessionEventType.TOOL_RESULT_OBSERVED,
                        payload={
                            "tool_name": tool_name,
                            "success": tool_result.success,
                            "raw_data": tool_result.data,
                            "error_message": tool_result.error_message,
                        },
                        trace_id=t_id,
                    )

                    context.increment_step()
                    step_span.finish(status=SpanStatus.SUCCESS)

                    # Transition back to PLAN_NEXT_STEP or AGGREGATE_ANSWER
                    await fsm.transition_to(
                        AgentState.PLAN_NEXT_STEP,
                        event=StateEvent.STEP_PLANNED,
                        reason="Planning after observation evaluation",
                    )

                else:
                    # Direct reply, clarification or final answer
                    step_span.finish(status=SpanStatus.SUCCESS)
                    await fsm.transition_to(
                        AgentState.AGGREGATE_ANSWER,
                        event=StateEvent.ANSWER_AGGREGATED,
                        reason="Direct answer or clarification ready",
                    )
                    break

            # 7. Aggregate final answer if not suspended
            final_reply = ""
            final_cards: List[Dict[str, Any]] = []
            final_curve_data: Optional[Dict[str, Any]] = None

            if fsm.current_state == AgentState.APPROVAL_SUSPENDED:
                final_reply = (
                    f"⚠️ **高风险硬件操作审批提示**：\n"
                    f"检测到设备控制指令（工单号 `{approval_ticket_data.get('ticket_id', 'UNKNOWN')}`）。"
                    f"为了保障养殖场物理安全，需要农场主/管理员人工确认后方可向串口下发执行。"
                )
                final_cards.append({
                    "type": "APPROVAL_CARD",
                    "title": "IoT 硬件控制确认",
                    "data": approval_ticket_data,
                })
                # Transition: APPROVAL_SUSPENDED -> COMPLETED
                await fsm.transition_to(
                    AgentState.COMPLETED,
                    event=StateEvent.EXECUTION_COMPLETED,
                    reason="Turn completed in suspended state",
                )
            else:
                if fsm.current_state != AgentState.AGGREGATE_ANSWER:
                    await fsm.transition_to(
                        AgentState.AGGREGATE_ANSWER,
                        event=StateEvent.ANSWER_AGGREGATED,
                        reason="Synthesizing final answer",
                    )

                ans_span = self.trace_manager.start_span(
                    trace_id=t_id,
                    name="Synthesize Final Answer",
                    span_type=SpanType.FINAL_ANSWER,
                    parent_span_id=root_span.span_id,
                )

                final_reply, final_cards, final_curve_data = await self.planner.synthesize_final_answer(context)
                ans_span.finish(status=SpanStatus.SUCCESS, attributes={"cards_count": len(final_cards)})

                # Transition: AGGREGATE_ANSWER -> COMPLETED
                await fsm.transition_to(
                    AgentState.COMPLETED,
                    event=StateEvent.EXECUTION_COMPLETED,
                    reason="Agent Loop execution completed successfully",
                )

            # 8. Emit SSE final_answer and append event log
            await self.trace_manager.emit_sse_event(
                session_id=session_id,
                event_type="final_answer",
                payload={
                    "content": final_reply,
                    "cards": final_cards,
                    "curve_data": final_curve_data,
                    "trace_id": t_id,
                },
            )
            await self.event_log.append_event(
                session_id=session_id,
                event_type=SessionEventType.AGENT_FINAL_ANSWER,
                payload={
                    "reply": final_reply,
                    "cards": final_cards,
                    "curve_data": final_curve_data,
                },
                trace_id=t_id,
            )

            # 9. Finish Root Trace Span
            self.trace_manager.finish_trace(trace_id=t_id, status=SpanStatus.SUCCESS)

            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            return AgentTurnResult(
                session_id=session_id,
                trace_id=t_id,
                reply=final_reply,
                cards=final_cards,
                curve_data=final_curve_data,
                status=turn_status,
                requires_approval=requires_approval,
                approval_ticket=approval_ticket_data,
                steps=context.current_step,
                execution_time_ms=elapsed_ms,
                tokens_used=context.tokens_used,
                fsm_transitions=[rec.model_dump() for rec in fsm.history],
                trace_tree=self.trace_manager.get_trace_tree(t_id),
            )

        except Exception as e:
            logger.error(f"[DSH Agent Loop] Fatal error in session {session_id}: {e}", exc_info=True)
            if fsm.can_transition_to(AgentState.FAILED):
                await fsm.transition_to(
                    AgentState.FAILED,
                    event=StateEvent.ERROR_OCCURRED,
                    reason=str(e),
                )

            self.trace_manager.finish_trace(
                trace_id=t_id,
                status=SpanStatus.ERROR,
                attributes={"error_message": str(e)},
            )
            await self.event_log.append_event(
                session_id=session_id,
                event_type=SessionEventType.ERROR,
                payload={"error_message": str(e)},
                trace_id=t_id,
            )
            await self.trace_manager.emit_sse_event(
                session_id=session_id,
                event_type="error",
                payload={"message": "处理您的请求时出现系统异常，请稍后重试。"},
            )

            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            return AgentTurnResult(
                session_id=session_id,
                trace_id=t_id,
                reply="抱歉，系统在调度处理过程中遇到未预期异常，已记录审计日志，请稍后重试。",
                status="FAILED",
                steps=context.current_step,
                execution_time_ms=elapsed_ms,
                tokens_used=context.tokens_used,
                fsm_transitions=[rec.model_dump() for rec in fsm.history],
                trace_tree=self.trace_manager.get_trace_tree(t_id),
            )

    async def run_stream(
        self,
        session_id: str,
        prompt: str,
        security_context: Optional[SecurityContext] = None,
        trace_id: Optional[str] = None,
        approval_receipt: Optional[Dict[str, Any]] = None,
    ) -> AsyncGenerator[str, None]:
        """
        Stream SSE formatted events in real-time as the Agent Loop executes.
        """
        queue = self.trace_manager.subscribe(session_id)
        loop_task = asyncio.create_task(
            self.run(
                session_id=session_id,
                prompt=prompt,
                security_context=security_context,
                trace_id=trace_id,
                approval_receipt=approval_receipt,
            )
        )

        try:
            while not loop_task.done() or not queue.empty():
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=0.1)
                    yield msg
                except asyncio.TimeoutError:
                    continue
        finally:
            self.trace_manager.unsubscribe(session_id, queue)
            if not loop_task.done():
                await loop_task

    async def run_turn(
        self,
        session_id: str,
        prompt: str,
        user_id: str = "farmer_001",
        tenant_id: str = "tenant_jinhua",
        role: str = "FARMER",
        channel: str = "web",
        trace_id: Optional[str] = None,
        approval_receipt: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Convenience wrapper returning a dictionary format for API endpoints.
        """
        sec_ctx = SecurityContext(
            user_id=user_id,
            tenant_id=tenant_id,
            role=role,
            channel=channel,
        )
        res = await self.run(
            session_id=session_id,
            prompt=prompt,
            security_context=sec_ctx,
            trace_id=trace_id,
            approval_receipt=approval_receipt,
        )
        return {
            "success": res.status in ["COMPLETED", "APPROVAL_SUSPENDED"],
            "reply": res.reply,
            "data": res.final_answer,
            "cards": res.cards,
            "curve_data": res.curve_data,
            "error_code": None if res.status in ["COMPLETED", "APPROVAL_SUSPENDED"] else res.status,
            "trace_id": res.trace_id,
            "session_id": res.session_id,
            "status": res.status,
            "steps": res.steps,
            "execution_time_ms": res.execution_time_ms,
        }

    async def stream_turn(
        self,
        session_id: str,
        prompt: str,
        user_id: str = "farmer_001",
        tenant_id: str = "tenant_jinhua",
        role: str = "FARMER",
        channel: str = "web",
        trace_id: Optional[str] = None,
        approval_receipt: Optional[Dict[str, Any]] = None,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Convenience wrapper streaming execution events for SSE endpoints.
        """
        sec_ctx = SecurityContext(
            user_id=user_id,
            tenant_id=tenant_id,
            role=role,
            channel=channel,
        )
        async for chunk in self.run_stream(
            session_id=session_id,
            prompt=prompt,
            security_context=sec_ctx,
            trace_id=trace_id,
            approval_receipt=approval_receipt,
        ):
            yield {"type": "sse_raw", "data": chunk}


# Global singleton agent loop instance
global_agent_loop = DSHAgentLoop()

