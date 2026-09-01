# -*- coding: utf-8 -*-
"""
PigBot DSH - Core Agent Loop & FSM Runtime Unit Tests
=====================================================
Tests:
1. 10-State Deterministic FSM transitions, event triggers, guards, and hooks.
2. ExecutionContext step limits, token budgeting, and scratchpad management.
3. Multi-step ReAct Agent Loop execution across domain tools.
4. L3 IoT High-Risk Approval Hard Gate suspension and receipt resumption.
5. Max iterations guard against infinite loops.
6. Real-time SSE event stream generation.
7. Multi-tenant security context propagation and audit tracking.
"""

import asyncio
import os
import sys
import shutil
import tempfile
from unittest.mock import AsyncMock, patch
import pytest

# Ensure root paths are in sys.path
_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_DSH_DIR = os.path.abspath(os.path.join(_CURRENT_DIR, ".."))
_AI_SERVICE_DIR = os.path.abspath(os.path.join(_CURRENT_DIR, "../.."))
_PIG_RAG_DIR = os.path.join(_AI_SERVICE_DIR, "pig_rag")

for p in [_AI_SERVICE_DIR, _DSH_DIR, _PIG_RAG_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

try:
    from runtime.agent_loop import (
        AgentTurnResult,
        BasePlanner,
        DSHAgentLoop,
        PlannerDecision,
        RuleAndIntentPlanner,
    )
    from runtime.context import (
        ExecutionContext,
        MaxIterationsExceededError,
        TokenBudgetExceededError,
    )
    from runtime.fsm import (
        AgentState,
        DSHFSM,
        InvalidStateTransitionError,
        StateEvent,
    )
    from session.event_log import SessionEventLog
    from session.state_recovery import SessionStateRecoveryEngine
    from telemetry.trace import SpanStatus, TraceManager
    from tools.contracts import RiskLevel, SecurityContext, ToolContract, ToolResult
    from tools.registry import ToolRegistry
    from tools import register_all_default_tools
except ImportError:
    from pigbot_dsh.runtime.agent_loop import (
        AgentTurnResult,
        BasePlanner,
        DSHAgentLoop,
        PlannerDecision,
        RuleAndIntentPlanner,
    )
    from pigbot_dsh.runtime.context import (
        ExecutionContext,
        MaxIterationsExceededError,
        TokenBudgetExceededError,
    )
    from pigbot_dsh.runtime.fsm import (
        AgentState,
        DSHFSM,
        InvalidStateTransitionError,
        StateEvent,
    )
    from pigbot_dsh.session.event_log import SessionEventLog
    from pigbot_dsh.session.state_recovery import SessionStateRecoveryEngine
    from pigbot_dsh.telemetry.trace import SpanStatus, TraceManager
    from pigbot_dsh.tools.contracts import RiskLevel, SecurityContext, ToolContract, ToolResult
    from pigbot_dsh.tools.registry import ToolRegistry
    from pigbot_dsh.tools import register_all_default_tools


@pytest.fixture
def temp_dir():
    tmp = tempfile.mkdtemp(prefix="pigbot_agent_loop_test_")
    yield tmp
    shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture
def test_event_log(temp_dir):
    return SessionEventLog(storage_dir=temp_dir)


@pytest.fixture
def test_recovery_engine(test_event_log):
    return SessionStateRecoveryEngine(event_log=test_event_log)


@pytest.fixture
def test_trace_manager():
    return TraceManager()


@pytest.fixture
def test_registry():
    registry = ToolRegistry()
    register_all_default_tools(registry)
    return registry


@pytest.fixture
def agent_loop(test_registry, test_event_log, test_recovery_engine, test_trace_manager):
    return DSHAgentLoop(
        registry=test_registry,
        event_log=test_event_log,
        state_recovery_engine=test_recovery_engine,
        trace_manager=test_trace_manager,
        max_steps=10,
        token_budget=8192,
    )


# ============================================================================
# 1. Tests for 10-State Deterministic FSM
# ============================================================================

class TestDSHFSM:
    """Test suite for DSH FSM state transitions, guards, and hooks."""

    @pytest.mark.asyncio
    async def test_valid_deterministic_transition_path(self):
        fsm = DSHFSM(initial_state=AgentState.INIT)
        assert fsm.current_state == AgentState.INIT

        await fsm.transition_to(AgentState.RECEIVE_PROMPT)
        assert fsm.current_state == AgentState.RECEIVE_PROMPT

        await fsm.transition_to(AgentState.RESOLVE_CONTEXT)
        assert fsm.current_state == AgentState.RESOLVE_CONTEXT

        await fsm.transition_to(AgentState.PLAN_NEXT_STEP)
        assert fsm.current_state == AgentState.PLAN_NEXT_STEP

        await fsm.transition_to(AgentState.DISPATCH_TOOL)
        assert fsm.current_state == AgentState.DISPATCH_TOOL

        await fsm.transition_to(AgentState.AWAIT_TOOL_RESULT)
        assert fsm.current_state == AgentState.AWAIT_TOOL_RESULT

        await fsm.transition_to(AgentState.EVALUATE_OBSERVATION)
        assert fsm.current_state == AgentState.EVALUATE_OBSERVATION

        await fsm.transition_to(AgentState.AGGREGATE_ANSWER)
        assert fsm.current_state == AgentState.AGGREGATE_ANSWER

        await fsm.transition_to(AgentState.COMPLETED)
        assert fsm.current_state == AgentState.COMPLETED
        assert fsm.is_terminal() is True

    @pytest.mark.asyncio
    async def test_invalid_transition_rejected(self):
        fsm = DSHFSM(initial_state=AgentState.INIT)

        # Illegal jump: INIT directly to AGGREGATE_ANSWER
        with pytest.raises(InvalidStateTransitionError):
            await fsm.transition_to(AgentState.AGGREGATE_ANSWER)

        # Illegal jump: RECEIVE_PROMPT directly to COMPLETED
        await fsm.transition_to(AgentState.RECEIVE_PROMPT)
        with pytest.raises(InvalidStateTransitionError):
            await fsm.transition_to(AgentState.COMPLETED)

    @pytest.mark.asyncio
    async def test_fsm_hooks_lifecycle(self):
        fsm = DSHFSM(initial_state=AgentState.INIT)
        entered_states = []
        exited_states = []

        def on_enter(from_s, to_s, evt):
            entered_states.append(to_s)

        def on_exit(from_s, to_s, evt):
            exited_states.append(from_s)

        fsm.add_on_enter_hook(AgentState.RECEIVE_PROMPT, on_enter)
        fsm.add_on_exit_hook(AgentState.INIT, on_exit)

        await fsm.transition_to(AgentState.RECEIVE_PROMPT)
        assert AgentState.INIT in exited_states
        assert AgentState.RECEIVE_PROMPT in entered_states

    @pytest.mark.asyncio
    async def test_trigger_events_and_failure(self):
        fsm = DSHFSM(initial_state=AgentState.INIT)

        await fsm.trigger(StateEvent.PROMPT_RECEIVED)
        assert fsm.current_state == AgentState.RECEIVE_PROMPT

        # Trigger ERROR_OCCURRED -> FAILED
        await fsm.trigger(StateEvent.ERROR_OCCURRED, reason="Unexpected exception")
        assert fsm.current_state == AgentState.FAILED
        assert fsm.is_terminal() is True


# ============================================================================
# 2. Tests for ExecutionContext Limits & Scratchpad
# ============================================================================

class TestExecutionContext:
    """Test suite for ExecutionContext boundaries."""

    def test_step_increment_and_max_steps_guard(self):
        ctx = ExecutionContext(session_id="sess_step_test", max_steps=3)
        assert ctx.current_step == 0

        ctx.increment_step()
        assert ctx.current_step == 1
        ctx.increment_step()
        assert ctx.current_step == 2
        ctx.increment_step()
        assert ctx.current_step == 3

        with pytest.raises(MaxIterationsExceededError):
            ctx.increment_step(raise_on_exceed=True)

    def test_token_budget_tracking(self):
        ctx = ExecutionContext(session_id="sess_token_test", token_budget=100)
        ctx.record_token_usage(prompt_tokens=40, completion_tokens=30)
        assert ctx.tokens_used == 70
        assert ctx.is_budget_exhausted() is False

        with pytest.raises(TokenBudgetExceededError):
            ctx.record_token_usage(prompt_tokens=40, completion_tokens=10, raise_on_exceed=True)

    def test_scratchpad_thought_action_observation(self):
        ctx = ExecutionContext(session_id="sess_pad")
        ctx.add_thought("Need to query pig 5", step=1)
        ctx.add_action("get_single_pig_snapshot", {"pig_id": "PIG005"}, step=1)
        ctx.add_observation(
            "get_single_pig_snapshot",
            ToolResult.ok({"pig_id": "PIG005", "weight": 42.0}),
            step=1,
        )

        assert len(ctx.scratchpad) == 3
        summary = ctx.get_scratchpad_summary()
        assert "Thought (Step 1): Need to query pig 5" in summary
        assert "Action (Step 1): Tool 'get_single_pig_snapshot'" in summary
        assert "Observation (Step 1): [SUCCESS]" in summary


# ============================================================================
# 3. Tests for DSHAgentLoop End-to-End Execution
# ============================================================================

class TestDSHAgentLoopExecution:
    """Test suite for full ReAct agent loop executions."""

    @pytest.mark.asyncio
    async def test_growth_prediction_turn_execution(self, agent_loop):
        session_id = "sess_growth_01"
        prompt = "3号舍的5号猪今天长势怎么样？未来几天能长几斤？"
        sec_ctx = SecurityContext(tenant_id="tenant_jinhua", user_id="farmer_zhang", roles=["farmer"])

        result = await agent_loop.run(session_id=session_id, prompt=prompt, security_context=sec_ctx)

        assert isinstance(result, AgentTurnResult)
        assert result.status == "COMPLETED"
        assert result.requires_approval is False
        assert "PIG005" in result.reply or "5号猪" in result.reply
        assert "Gompertz" in result.reply
        assert result.curve_data is not None
        assert len(result.cards) >= 1
        assert result.cards[0]["type"] == "GROWTH_CURVE_CARD"
        assert len(result.fsm_transitions) >= 6

    @pytest.mark.asyncio
    async def test_environment_query_turn_execution(self, agent_loop):
        session_id = "sess_env_01"
        prompt = "查一下当前01扇区保育舍的环境温湿度和氨气指标"
        sec_ctx = SecurityContext(tenant_id="tenant_jinhua", user_id="farmer_zhang", roles=["farmer"])

        result = await agent_loop.run(session_id=session_id, prompt=prompt, security_context=sec_ctx)

        assert result.status == "COMPLETED"
        assert "环控" in result.reply or "温度" in result.reply
        assert len(result.cards) >= 1
        assert result.cards[0]["type"] == "ENVIRONMENT_METRICS_CARD"

    @pytest.mark.asyncio
    async def test_disease_diagnosis_turn_execution(self, agent_loop):
        session_id = "sess_disease_01"
        prompt = "这头猪有明显的咳嗽症状，体温发烧偏高，食欲不振，请问是什么病？"
        sec_ctx = SecurityContext(tenant_id="tenant_jinhua", user_id="farmer_zhang", roles=["farmer"])

        result = await agent_loop.run(session_id=session_id, prompt=prompt, security_context=sec_ctx)

        assert result.status == "COMPLETED"
        assert "诊断" in result.reply
        assert len(result.cards) >= 1
        assert result.cards[0]["type"] == "DISEASE_DIAGNOSIS_CARD"

    @pytest.mark.asyncio
    async def test_knowledge_rag_turn_execution(self, agent_loop):
        session_id = "sess_rag_01"
        prompt = "金华两头乌这个品种有什么主要的外貌特征和肉质优势？"
        sec_ctx = SecurityContext(tenant_id="tenant_jinhua", user_id="farmer_zhang", roles=["farmer"])

        result = await agent_loop.run(session_id=session_id, prompt=prompt, security_context=sec_ctx)

        assert result.status == "COMPLETED"
        assert "两头乌" in result.reply

    @pytest.mark.asyncio
    async def test_direct_reply_without_tool(self, agent_loop):
        session_id = "sess_hello"
        prompt = "你好，你是谁？"

        result = await agent_loop.run(session_id=session_id, prompt=prompt)
        assert result.status == "COMPLETED"
        assert "PigBot" in result.reply
        assert len(result.cards) == 0


# ============================================================================
# 4. Tests for IoT L3 Hard Gate Suspension & Resumption
# ============================================================================

class TestIoTApprovalHardGateWorkflow:
    """Test suite for high-risk device control suspension and resumption."""

    @pytest.mark.asyncio
    async def test_iot_control_triggers_approval_suspended(self, agent_loop):
        session_id = "sess_iot_gate"
        prompt = "把01舍的风机打开，调节风速到80%"
        # TECHNICIAN: on the control_iot_device whitelist, so the call reaches the
        # L3 approval gate instead of being refused by RBAC first.
        sec_ctx = SecurityContext(tenant_id="tenant_jinhua", user_id="operator_01", roles=["operator"])

        result = await agent_loop.run(session_id=session_id, prompt=prompt, security_context=sec_ctx)

        assert result.status == "APPROVAL_SUSPENDED"
        assert result.requires_approval is True
        assert result.approval_ticket is not None
        ticket = result.approval_ticket
        assert ticket["tool_name"] == "control_iot_device"
        assert ticket["requested_by"] == "operator_01"
        assert ticket["tenant_id"] == "tenant_jinhua"
        assert ticket["ticket_id"].startswith("TICKET_")
        assert len(result.cards) >= 1
        assert result.cards[0]["type"] == "APPROVAL_CARD"

    @pytest.mark.asyncio
    async def test_iot_control_resumption_with_approval_receipt(
        self, agent_loop, approve_ticket
    ):
        """
        The full suspend -> human approves -> resume sequence.

        The token can no longer be a literal: it is an HMAC receipt over the
        ticket the first turn minted, so the test has to approve that ticket.
        """
        session_id = "sess_iot_resume"
        prompt = "把01舍的风机打开，调节风速到80%"
        sec_ctx = SecurityContext(tenant_id="tenant_jinhua", user_id="admin_01", roles=["admin"])

        suspended = await agent_loop.run(
            session_id=session_id, prompt=prompt, security_context=sec_ctx
        )
        assert suspended.status == "APPROVAL_SUSPENDED"
        ticket = suspended.approval_ticket

        receipt = {
            "approval_token": approve_ticket(
                ticket["ticket_id"], tenant_id=ticket["tenant_id"]
            )
        }

        with patch("v1.logic.iot_controller.IoTManager.send_command", new_callable=AsyncMock) as mock_send:
            mock_send.return_value = "ESP32_ACK"
            result = await agent_loop.run(
                session_id=session_id,
                prompt=prompt,
                security_context=sec_ctx,
                approval_receipt=receipt,
            )

            assert result.status == "COMPLETED"
            assert result.requires_approval is False
            assert "执行成功" in result.reply or "已执行" in result.reply
            mock_send.assert_called_once_with("1")


# ============================================================================
# 5. Tests for Streaming SSE Protocol
# ============================================================================

class TestAgentLoopStreaming:
    """Test suite for SSE streaming generator."""

    @pytest.mark.asyncio
    async def test_run_stream_yields_sse_events(self, agent_loop):
        session_id = "sess_stream_01"
        prompt = "查询01扇区保育舍环境"

        events_received = []
        async for chunk in agent_loop.run_stream(session_id=session_id, prompt=prompt):
            events_received.append(chunk)

        assert len(events_received) >= 2
        combined = "".join(events_received)
        assert "event: thought" in combined
        assert "event: final_answer" in combined


# ============================================================================
# 6. Tests for Max Iterations & Fallback Handling
# ============================================================================

class TestAgentLoopMaxIterationsAndFallback:
    """Test resilience against planner loops and tool failures."""

    @pytest.mark.asyncio
    async def test_max_iterations_guard_prevents_infinite_loop(
        self, test_registry, test_event_log, test_recovery_engine, test_trace_manager
    ):
        """Mock a looping planner that always asks for tool execution without stopping."""
        class LoopingPlanner(BasePlanner):
            async def plan_step(self, ctx, tools):
                return PlannerDecision(
                    decision_type="TOOL",
                    thought="Infinite loop probing step...",
                    tool_name="get_single_pig_snapshot",
                    tool_args={"pig_id": "PIG001"},
                )

            async def synthesize_final_answer(self, ctx):
                return "Fallback answer after max steps reached", [], None

        loop_engine = DSHAgentLoop(
            registry=test_registry,
            event_log=test_event_log,
            state_recovery_engine=test_recovery_engine,
            trace_manager=test_trace_manager,
            planner=LoopingPlanner(),
            max_steps=3,
        )

        result = await loop_engine.run(session_id="sess_loop_guard", prompt="test loop")
        assert result.status == "MAX_ITERATIONS"
        assert result.steps == 3
        assert "Fallback answer" in result.reply

    @pytest.mark.asyncio
    async def test_tool_failure_recovery_without_crash(
        self, test_registry, test_event_log, test_recovery_engine, test_trace_manager,
        admin_principal,
    ):
        """Verify when tool fails, agent loop catches observation, records it, and produces safe explanation."""
        # Needs a real principal: without one the dispatch gate refuses the call
        # up front and `broken_handler` would never run, so the test would pass
        # on the identity error instead of on the handler crash it targets.
        broken_registry = ToolRegistry(default_security_context=admin_principal)
        # Register dummy failing tool
        contract = ToolContract(name="failing_tool", description="Always fails")
        async def broken_handler(args, ctx):
            raise RuntimeError("Database connection pool exhausted")
        broken_registry.register_tool(contract, broken_handler)

        class FailingPlanner(BasePlanner):
            async def plan_step(self, ctx, tools):
                if not ctx.tool_execution_history:
                    return PlannerDecision(decision_type="TOOL", thought="Calling broken tool", tool_name="failing_tool", tool_args={})
                return PlannerDecision(decision_type="FINAL_ANSWER", thought="Synthesizing error")

            async def synthesize_final_answer(self, ctx):
                return await RuleAndIntentPlanner().synthesize_final_answer(ctx)

        loop_engine = DSHAgentLoop(
            registry=broken_registry,
            event_log=test_event_log,
            state_recovery_engine=test_recovery_engine,
            trace_manager=test_trace_manager,
            planner=FailingPlanner(),
        )

        result = await loop_engine.run(
            session_id="sess_failing_tool",
            prompt="test failing tool",
            security_context=admin_principal,
        )
        assert result.status == "COMPLETED"
        assert "发生错误" in result.reply or "异常" in result.reply

        # Pin the failure mode: the handler must actually have been invoked and
        # raised. Asserting only on the reply text let this test keep passing
        # when the call was refused before dispatch for an unrelated reason.
        events = await test_event_log.get_events("sess_failing_tool")
        blob = " ".join(e.to_json() for e in events)
        assert "Database connection pool exhausted" in blob
        assert "SECURITY_CONTEXT_REQUIRED" not in blob
