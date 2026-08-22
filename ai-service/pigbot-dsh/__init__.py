# -*- coding: utf-8 -*-
"""
PigBot DeepSeek Harness (DSH) Architecture Module
================================================
DSH is the cognitive and orchestration harness for PigBot, providing deterministic
FSM agent loops, atomic tool contracts, MCP protocol adapters, immutable session event
stores, multi-tenant security gates, and hierarchical telemetry.
"""

__version__ = "1.0.0"

try:
    from .runtime import (
        AgentState,
        AgentTurnResult,
        BasePlanner,
        DSHAgentLoop,
        DSHFSM,
        ExecutionContext,
        InvalidStateTransitionError,
        MaxIterationsExceededError,
        PlannerDecision,
        RuleAndIntentPlanner,
        StateEvent,
        TokenBudgetExceededError,
    )
    from .session import (
        EntityResolutionResult,
        SessionEvent,
        SessionEventLog,
        SessionEventType,
        SessionState,
        SessionStateRecoveryEngine,
        global_session_event_log,
        global_state_recovery_engine,
        standardize_pen_id,
        standardize_pig_id,
    )
    from .telemetry import (
        SpanStatus,
        SpanType,
        TraceManager,
        TraceSpan,
        global_trace_manager,
    )
    from .tools import (
        CircuitBreaker,
        RiskLevel,
        SecurityContext,
        ToolContract,
        ToolParameter,
        ToolRegistry,
        ToolResult,
        global_tool_registry,
        register_all_default_tools,
    )
except (ImportError, ValueError):
    pass
