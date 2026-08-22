# -*- coding: utf-8 -*-
"""
PigBot DSH - 10-State Deterministic Finite State Machine (FSM)
==============================================================
Defines the 10 core states of the DSH Agent Runtime, valid deterministic
transitions, event triggers, transition guards, history recording, and lifecycle hooks.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import time
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Awaitable, Callable, Dict, List, Optional, Set, Union
from pydantic import BaseModel, ConfigDict, Field

logger = logging.getLogger("pigbot_dsh.runtime.fsm")


class AgentState(str, Enum):
    """
    10 Core States (+ 1 Terminal Failure State) of the PigBot DSH FSM.
    """
    INIT = "INIT"
    RECEIVE_PROMPT = "RECEIVE_PROMPT"
    RESOLVE_CONTEXT = "RESOLVE_CONTEXT"
    PLAN_NEXT_STEP = "PLAN_NEXT_STEP"
    DISPATCH_TOOL = "DISPATCH_TOOL"
    AWAIT_TOOL_RESULT = "AWAIT_TOOL_RESULT"
    EVALUATE_OBSERVATION = "EVALUATE_OBSERVATION"
    APPROVAL_SUSPENDED = "APPROVAL_SUSPENDED"
    AGGREGATE_ANSWER = "AGGREGATE_ANSWER"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class StateEvent(str, Enum):
    """
    Events triggering state transitions in DSH runtime.
    """
    PROMPT_RECEIVED = "PROMPT_RECEIVED"
    CONTEXT_RESOLVED = "CONTEXT_RESOLVED"
    STEP_PLANNED = "STEP_PLANNED"
    TOOL_DISPATCHED = "TOOL_DISPATCHED"
    RESULT_RECEIVED = "RESULT_RECEIVED"
    OBSERVATION_EVALUATED = "OBSERVATION_EVALUATED"
    APPROVAL_REQUIRED = "APPROVAL_REQUIRED"
    APPROVAL_GRANTED = "APPROVAL_GRANTED"
    APPROVAL_REJECTED = "APPROVAL_REJECTED"
    ANSWER_AGGREGATED = "ANSWER_AGGREGATED"
    EXECUTION_COMPLETED = "EXECUTION_COMPLETED"
    ERROR_OCCURRED = "ERROR_OCCURRED"
    RESET = "RESET"


class InvalidStateTransitionError(Exception):
    """Raised when an illegal state transition is attempted."""
    def __init__(self, from_state: AgentState, to_state: AgentState, reason: Optional[str] = None):
        msg = f"Invalid state transition: '{from_state.value}' -> '{to_state.value}'"
        if reason:
            msg += f" ({reason})"
        super().__init__(msg)
        self.from_state = from_state
        self.to_state = to_state


class StateTransitionRecord(BaseModel):
    """Record of a state transition."""
    from_state: AgentState
    to_state: AgentState
    event: Optional[StateEvent] = None
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    reason: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    model_config = ConfigDict(extra="ignore")


# Deterministic transition rule matrix
_VALID_TRANSITIONS: Dict[AgentState, Set[AgentState]] = {
    AgentState.INIT: {AgentState.RECEIVE_PROMPT, AgentState.FAILED},
    AgentState.RECEIVE_PROMPT: {AgentState.RESOLVE_CONTEXT, AgentState.FAILED},
    AgentState.RESOLVE_CONTEXT: {AgentState.PLAN_NEXT_STEP, AgentState.AGGREGATE_ANSWER, AgentState.FAILED},
    AgentState.PLAN_NEXT_STEP: {
        AgentState.DISPATCH_TOOL,
        AgentState.AGGREGATE_ANSWER,
        AgentState.APPROVAL_SUSPENDED,
        AgentState.FAILED,
    },
    AgentState.DISPATCH_TOOL: {
        AgentState.AWAIT_TOOL_RESULT,
        AgentState.APPROVAL_SUSPENDED,
        AgentState.FAILED,
    },
    AgentState.AWAIT_TOOL_RESULT: {
        AgentState.EVALUATE_OBSERVATION,
        AgentState.APPROVAL_SUSPENDED,
        AgentState.FAILED,
    },
    AgentState.EVALUATE_OBSERVATION: {
        AgentState.PLAN_NEXT_STEP,
        AgentState.AGGREGATE_ANSWER,
        AgentState.FAILED,
    },
    AgentState.APPROVAL_SUSPENDED: {
        AgentState.DISPATCH_TOOL,
        AgentState.PLAN_NEXT_STEP,
        AgentState.AGGREGATE_ANSWER,
        AgentState.COMPLETED,
        AgentState.FAILED,
    },
    AgentState.AGGREGATE_ANSWER: {AgentState.COMPLETED, AgentState.FAILED},
    AgentState.COMPLETED: {AgentState.INIT},
    AgentState.FAILED: {AgentState.INIT},
}

# Event to target state mapping based on current state
_EVENT_TRANSITION_MAP: Dict[Tuple[AgentState, StateEvent], AgentState] = {
    (AgentState.INIT, StateEvent.PROMPT_RECEIVED): AgentState.RECEIVE_PROMPT,
    (AgentState.RECEIVE_PROMPT, StateEvent.CONTEXT_RESOLVED): AgentState.RESOLVE_CONTEXT,
    (AgentState.RESOLVE_CONTEXT, StateEvent.STEP_PLANNED): AgentState.PLAN_NEXT_STEP,
    (AgentState.RESOLVE_CONTEXT, StateEvent.ANSWER_AGGREGATED): AgentState.AGGREGATE_ANSWER,
    (AgentState.PLAN_NEXT_STEP, StateEvent.TOOL_DISPATCHED): AgentState.DISPATCH_TOOL,
    (AgentState.PLAN_NEXT_STEP, StateEvent.ANSWER_AGGREGATED): AgentState.AGGREGATE_ANSWER,
    (AgentState.PLAN_NEXT_STEP, StateEvent.APPROVAL_REQUIRED): AgentState.APPROVAL_SUSPENDED,
    (AgentState.DISPATCH_TOOL, StateEvent.TOOL_DISPATCHED): AgentState.AWAIT_TOOL_RESULT,
    (AgentState.DISPATCH_TOOL, StateEvent.APPROVAL_REQUIRED): AgentState.APPROVAL_SUSPENDED,
    (AgentState.AWAIT_TOOL_RESULT, StateEvent.RESULT_RECEIVED): AgentState.EVALUATE_OBSERVATION,
    (AgentState.AWAIT_TOOL_RESULT, StateEvent.APPROVAL_REQUIRED): AgentState.APPROVAL_SUSPENDED,
    (AgentState.EVALUATE_OBSERVATION, StateEvent.STEP_PLANNED): AgentState.PLAN_NEXT_STEP,
    (AgentState.EVALUATE_OBSERVATION, StateEvent.ANSWER_AGGREGATED): AgentState.AGGREGATE_ANSWER,
    (AgentState.APPROVAL_SUSPENDED, StateEvent.APPROVAL_GRANTED): AgentState.DISPATCH_TOOL,
    (AgentState.APPROVAL_SUSPENDED, StateEvent.APPROVAL_REJECTED): AgentState.AGGREGATE_ANSWER,
    (AgentState.APPROVAL_SUSPENDED, StateEvent.EXECUTION_COMPLETED): AgentState.COMPLETED,
    (AgentState.AGGREGATE_ANSWER, StateEvent.EXECUTION_COMPLETED): AgentState.COMPLETED,
    (AgentState.COMPLETED, StateEvent.RESET): AgentState.INIT,
    (AgentState.FAILED, StateEvent.RESET): AgentState.INIT,
}

HookCallback = Callable[[AgentState, AgentState, Optional[StateEvent]], Union[None, Awaitable[None]]]


class DSHFSM:
    """
    Deterministic Finite State Machine for PigBot DSH Agent Loop.
    Enforces valid transitions and maintains transition history and lifecycle hooks.
    """

    def __init__(self, initial_state: AgentState = AgentState.INIT):
        self._state: AgentState = initial_state
        self._history: List[StateTransitionRecord] = []
        self._on_enter_hooks: Dict[AgentState, List[HookCallback]] = {s: [] for s in AgentState}
        self._on_exit_hooks: Dict[AgentState, List[HookCallback]] = {s: [] for s in AgentState}
        self._on_transition_hooks: List[HookCallback] = []

    @property
    def current_state(self) -> AgentState:
        """Get the current state of FSM."""
        return self._state

    @property
    def history(self) -> List[StateTransitionRecord]:
        """Get the chronological list of state transitions."""
        return list(self._history)

    def is_terminal(self) -> bool:
        """Check if FSM is in a terminal state (COMPLETED or FAILED)."""
        return self._state in (AgentState.COMPLETED, AgentState.FAILED)

    def can_transition_to(self, target_state: AgentState) -> bool:
        """Check if transition from current state to target state is legally allowed."""
        allowed = _VALID_TRANSITIONS.get(self._state, set())
        return target_state in allowed

    async def transition_to(
        self,
        target_state: AgentState,
        event: Optional[StateEvent] = None,
        reason: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> StateTransitionRecord:
        """
        Execute deterministic transition to target_state with validation and lifecycle hooks.
        """
        from_state = self._state

        if not self.can_transition_to(target_state):
            err_msg = f"Cannot transition from {from_state.value} to {target_state.value}"
            logger.error(err_msg)
            raise InvalidStateTransitionError(from_state, target_state, reason=reason)

        # 1. Execute on_exit hooks for old state
        await self._invoke_hooks(self._on_exit_hooks[from_state], from_state, target_state, event)

        # 2. Update state
        self._state = target_state
        record = StateTransitionRecord(
            from_state=from_state,
            to_state=target_state,
            event=event,
            reason=reason,
            metadata=metadata or {},
        )
        self._history.append(record)
        logger.debug(
            f"[DSH FSM] State Transition: {from_state.value} -> {target_state.value} "
            f"[Event: {event.value if event else 'None'}] Reason: {reason or 'N/A'}"
        )

        # 3. Execute global transition hooks
        await self._invoke_hooks(self._on_transition_hooks, from_state, target_state, event)

        # 4. Execute on_enter hooks for new state
        await self._invoke_hooks(self._on_enter_hooks[target_state], from_state, target_state, event)

        return record

    async def trigger(
        self,
        event: StateEvent,
        reason: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> StateTransitionRecord:
        """
        Trigger state transition using a StateEvent.
        """
        if event == StateEvent.ERROR_OCCURRED:
            return await self.transition_to(
                AgentState.FAILED,
                event=event,
                reason=reason or "Unhandled error in Agent Loop",
                metadata=metadata,
            )

        if event == StateEvent.RESET:
            return await self.transition_to(
                AgentState.INIT,
                event=event,
                reason=reason or "FSM reset",
                metadata=metadata,
            )

        target_state = _EVENT_TRANSITION_MAP.get((self._state, event))
        if target_state is None:
            raise InvalidStateTransitionError(
                self._state,
                AgentState.FAILED,
                reason=f"No transition defined for event '{event.value}' in state '{self._state.value}'",
            )

        return await self.transition_to(
            target_state,
            event=event,
            reason=reason,
            metadata=metadata,
        )

    def reset(self) -> None:
        """Synchronously reset FSM to INIT state."""
        self._state = AgentState.INIT
        self._history.clear()

    def add_on_enter_hook(self, state: AgentState, callback: HookCallback) -> None:
        """Register hook called when entering state."""
        self._on_enter_hooks[state].append(callback)

    def add_on_exit_hook(self, state: AgentState, callback: HookCallback) -> None:
        """Register hook called when exiting state."""
        self._on_exit_hooks[state].append(callback)

    def add_on_transition_hook(self, callback: HookCallback) -> None:
        """Register hook called on every transition."""
        self._on_transition_hooks.append(callback)

    async def _invoke_hooks(
        self,
        hooks: List[HookCallback],
        from_state: AgentState,
        to_state: AgentState,
        event: Optional[StateEvent],
    ) -> None:
        """Safely invoke async or sync hooks."""
        for hook in hooks:
            try:
                res = hook(from_state, to_state, event)
                if inspect.isawaitable(res):
                    await res
            except Exception as e:
                logger.warning(f"Error in FSM hook {hook}: {e}")
