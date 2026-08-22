# -*- coding: utf-8 -*-
"""
PigBot DSH - Runtime Subsystem
==============================
Exports AgentState, StateEvent, DSHFSM, InvalidStateTransitionError,
ExecutionContext, MaxIterationsExceededError, TokenBudgetExceededError,
PlannerDecision, BasePlanner, RuleAndIntentPlanner, AgentTurnResult, and DSHAgentLoop.
"""

try:
    from .fsm import (
        AgentState,
        DSHFSM,
        InvalidStateTransitionError,
        StateEvent,
        StateTransitionRecord,
    )
    from .context import (
        ExecutionContext,
        MaxIterationsExceededError,
        TokenBudgetExceededError,
    )
    from .agent_loop import (
        AgentTurnResult,
        BasePlanner,
        DSHAgentLoop,
        PlannerDecision,
        RuleAndIntentPlanner,
    )
except (ImportError, ValueError):
    from runtime.fsm import (
        AgentState,
        DSHFSM,
        InvalidStateTransitionError,
        StateEvent,
        StateTransitionRecord,
    )
    from runtime.context import (
        ExecutionContext,
        MaxIterationsExceededError,
        TokenBudgetExceededError,
    )
    from runtime.agent_loop import (
        AgentTurnResult,
        BasePlanner,
        DSHAgentLoop,
        PlannerDecision,
        RuleAndIntentPlanner,
    )

__all__ = [
    "AgentState",
    "StateEvent",
    "DSHFSM",
    "InvalidStateTransitionError",
    "StateTransitionRecord",
    "ExecutionContext",
    "MaxIterationsExceededError",
    "TokenBudgetExceededError",
    "AgentTurnResult",
    "BasePlanner",
    "DSHAgentLoop",
    "PlannerDecision",
    "RuleAndIntentPlanner",
]
