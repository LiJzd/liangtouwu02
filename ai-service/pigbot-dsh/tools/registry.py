# -*- coding: utf-8 -*-
"""
PigBot DSH - Tool Registry & Execution Engine
============================================
Provides dynamic registration, decorator (@tool), parameter validation,
circuit breakers, retry with backoff, security context injection, and lifecycle hooks.
"""

from __future__ import annotations

import asyncio
import functools
import inspect
import logging
import re
import time
import uuid
from datetime import datetime, timezone, timedelta
from typing import Any, Awaitable, Callable, Dict, List, Optional, Type, Union

from .contracts import (
    RiskLevel,
    SecurityContext,
    ToolContract,
    ToolResult,
)

try:
    from ..security.rbac import InsufficientPermissionError, check_tool_permission
    from ..security.approval_gate import (
        ApprovalConfigurationError,
        ApprovalGateError,
        IoTApprovalGate,
        global_approval_gate,
    )
except (ImportError, ValueError):  # direct-module import (pytest pythonpath)
    from security.rbac import InsufficientPermissionError, check_tool_permission
    from security.approval_gate import (
        ApprovalConfigurationError,
        ApprovalGateError,
        IoTApprovalGate,
        global_approval_gate,
    )

logger = logging.getLogger("pigbot_dsh.tool_registry")

# Blocklist of suspicious injection / command strings in approval tokens
_INJECTION_TOKEN_PATTERN = re.compile(
    r"(?:DROP|TABLE|SELECT|DELETE|UPDATE|INSERT|EXEC|UNION|SCRIPT|SHADOW|PASSWD|ETC|\.\./|<|>|'|\"|;|\|)",
    re.IGNORECASE,
)

# NOTE: L3 approval tokens are no longer validated by shape.
#
# This module used to hold `_VALID_APPROVAL_PATTERNS` / `verify_approval_token()`,
# which accepted any string matching e.g. `AUTH_APPROVED_TICKET_\w+` — and the
# literal `MOCK_VALID_APPROVAL_TOKEN_ADMIN` — as proof of human approval. Since
# the token travels in LLM-visible tool arguments, that meant a model (or anyone
# posting a chat message) could actuate farm hardware by guessing a string.
#
# Approval is now proven cryptographically by `security.approval_gate`: a token
# is an HMAC receipt signature bound to a specific ticket, action, parameter set
# and tenant, redeemable exactly once. See `_check_l3_approval` below.


# Type alias for tool handler
ToolHandler = Callable[[Dict[str, Any], SecurityContext], Awaitable[Any]]
BeforeHook = Callable[[str, Dict[str, Any], SecurityContext], Awaitable[None]]
AfterHook = Callable[[str, Dict[str, Any], ToolResult, SecurityContext], Awaitable[None]]


class CircuitBreaker:
    """Per-tool circuit breaker state and logic"""

    def __init__(self, failure_threshold: int = 5, reset_timeout: float = 30.0):
        self.failure_threshold = failure_threshold
        self.reset_timeout = reset_timeout
        self.failure_count = 0
        self.last_failure_time = 0.0
        self.is_open = False

    def record_success(self) -> None:
        """Reset breaker upon successful execution"""
        self.failure_count = 0
        self.is_open = False

    def record_failure(self) -> None:
        """Record failure and trip circuit if threshold exceeded"""
        self.failure_count += 1
        self.last_failure_time = time.time()
        if self.failure_count >= self.failure_threshold:
            self.is_open = True
            logger.warning(
                f"Circuit breaker TRIPPED (open) after {self.failure_count} consecutive failures."
            )

    def allow_execution(self) -> bool:
        """Check if execution is allowed or circuit is open"""
        if not self.is_open:
            return True
        # Check if reset timeout elapsed (Half-Open state probe)
        if time.time() - self.last_failure_time > self.reset_timeout:
            logger.info("Circuit breaker entering HALF-OPEN state to probe service health.")
            return True
        return False


class ToolRegistry:
    """
    Central DSH Tool Registry and Invocation Dispatcher.
    Maintains all ToolContracts, handlers, circuit breakers, and hooks.
    """

    def __init__(
        self,
        default_security_context: Optional[SecurityContext] = None,
        approval_gate: Optional[IoTApprovalGate] = None,
    ):
        """
        Args:
            default_security_context: Identity to assume when `execute()` is called
                without one. Production MUST leave this as None so that an
                identity-less tool call is refused rather than silently authorized.
                Intended only for test harnesses and offline batch tooling that
                legitimately act as a fixed principal.
            approval_gate: L3 approval authority. Defaults to the process-wide
                gate, which is what the controller's `/approval/confirm` endpoint
                also uses — they must share ticket state or a ticket approved via
                HTTP would be unknown at redemption time.
        """
        self._default_security_context = default_security_context
        self._approval_gate = approval_gate or global_approval_gate
        self._tools: Dict[str, ToolContract] = {}
        self._handlers: Dict[str, ToolHandler] = {}
        self._circuit_breakers: Dict[str, CircuitBreaker] = {}
        self._before_hooks: List[BeforeHook] = []
        self._after_hooks: List[AfterHook] = []

    def register_tool(
        self,
        contract: ToolContract,
        handler: ToolHandler,
        failure_threshold: int = 5,
        reset_timeout: float = 30.0,
    ) -> None:
        """
        Register a tool contract with its async execution handler.
        """
        self._tools[contract.name] = contract
        self._handlers[contract.name] = handler
        self._circuit_breakers[contract.name] = CircuitBreaker(
            failure_threshold=failure_threshold,
            reset_timeout=reset_timeout,
        )
        logger.info(f"Registered Tool in DSH Registry: '{contract.name}' [Risk: {contract.risk_level.value}]")

    def tool(
        self,
        name: str,
        description: str,
        risk_level: RiskLevel = RiskLevel.L0,
        input_model: Optional[Type[Any]] = None,
        output_model: Optional[Type[Any]] = None,
        timeout_seconds: float = 30.0,
        max_retries: int = 0,
        retry_backoff_base: float = 0.5,
        side_effects: bool = False,
        is_deterministic: bool = True,
        requires_approval: bool = False,
    ) -> Callable[[Callable[..., Awaitable[Any]]], Callable[..., Awaitable[Any]]]:
        """
        Decorator to define and register an atomic tool handler.
        """
        def decorator(func: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
            contract = ToolContract(
                name=name,
                description=description,
                risk_level=risk_level,
                input_model=input_model,
                output_model=output_model,
                timeout_seconds=timeout_seconds,
                max_retries=max_retries,
                retry_backoff_base=retry_backoff_base,
                side_effects=side_effects,
                is_deterministic=is_deterministic,
                requires_approval=requires_approval or (risk_level == RiskLevel.L3),
            )

            # Adapt signature: handler accepts (args: dict, context: SecurityContext)
            sig = inspect.signature(func)
            param_count = len(sig.parameters)

            @functools.wraps(func)
            async def adaptive_handler(args: Dict[str, Any], context: SecurityContext) -> Any:
                if param_count == 1:
                    return await func(args)
                elif param_count >= 2:
                    return await func(args, context)
                else:
                    return await func()

            self.register_tool(contract, adaptive_handler)
            return func

        return decorator

    def get_tool(self, name: str) -> Optional[ToolContract]:
        """Retrieve ToolContract by name"""
        return self._tools.get(name)

    def get_handler(self, name: str) -> Optional[ToolHandler]:
        """Retrieve Tool handler by name"""
        return self._handlers.get(name)

    def list_tools(self) -> List[ToolContract]:
        """Return list of all registered tool contracts"""
        return list(self._tools.values())

    def list_tool_names(self) -> List[str]:
        """Return list of all registered tool names"""
        return list(self._tools.keys())

    def list_mcp_tools(self) -> List[Dict[str, Any]]:
        """Return all tools formatted according to Model Context Protocol (MCP) standard"""
        return [tool.to_mcp_tool_schema() for tool in self._tools.values()]

    def add_before_hook(self, hook: BeforeHook) -> None:
        """Register a pre-execution hook (e.g. telemetry/logging)"""
        self._before_hooks.append(hook)

    def add_after_hook(self, hook: AfterHook) -> None:
        """Register a post-execution hook (e.g. telemetry/audit)"""
        self._after_hooks.append(hook)

    def _check_l3_approval(
        self,
        tool_name: str,
        args: Dict[str, Any],
        contract: ToolContract,
        sec_ctx: SecurityContext,
        trace_events: List[Dict[str, Any]],
        start_time: float,
    ) -> Optional[ToolResult]:
        """
        Enforce the L3 human-approval gate.

        Returns a suspension ToolResult when the call must stop and wait for a
        human, or None when a valid approval was redeemed and execution may
        continue.

        A token that is absent, malformed, forged, expired, already used, or
        bound to different parameters all lead to the same outcome: a *fresh*
        ticket and a suspension. That is deliberate — it does not tell the caller
        which of those it was, and it cannot be used to enumerate live tickets.
        Issuing a new ticket is not a spam vector because reaching this point
        already required passing RBAC, and an authorized caller could mint
        tickets by simply omitting the token.
        """
        approval_token = args.get("approval_token")

        if approval_token:
            try:
                ticket = self._approval_gate.redeem_token(
                    approval_token,
                    expected_action=tool_name,
                    expected_parameters=args,
                    expected_tenant_id=sec_ctx.tenant_id,
                )
            except ApprovalGateError as exc:
                logger.warning(
                    "[AUDIT][APPROVAL-REJECT] user=%s tenant=%s tool=%s reason=%s: %s",
                    sec_ctx.user_id, sec_ctx.tenant_id, tool_name,
                    type(exc).__name__, exc,
                )
            else:
                logger.info(
                    "[AUDIT][APPROVAL-REDEEMED] ticket=%s tool=%s requester=%s approver=%s tenant=%s",
                    ticket.ticket_id, tool_name, ticket.user_id,
                    ticket.approved_by, ticket.tenant_id,
                )
                trace_events.append({
                    "event": "approval_redeemed",
                    "ticket_id": ticket.ticket_id,
                    "tool": tool_name,
                    "approver": ticket.approved_by,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })
                return None

        # No usable approval: mint a real signed ticket and suspend.
        try:
            ticket = self._approval_gate.create_ticket(
                action=tool_name,
                parameters={k: v for k, v in args.items() if k != "approval_token"},
                user_id=sec_ctx.user_id,
                tenant_id=sec_ctx.tenant_id,
                risk_level=contract.risk_level.value,
            )
        except ApprovalConfigurationError as exc:
            # Production with no signing secret. Refusing is the only safe
            # option: an unsigned ticket would be forgeable.
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            logger.error("[APPROVAL GATE] Cannot mint ticket for '%s': %s", tool_name, exc)
            return ToolResult.fail(
                error_message=(
                    f"High-risk operation '{tool_name}' cannot be authorized: "
                    f"the approval gate is not configured ({exc})"
                ),
                error_code="APPROVAL_GATE_UNAVAILABLE",
                execution_time_ms=elapsed_ms,
            )

        elapsed_ms = (time.perf_counter() - start_time) * 1000.0
        trace_events.append({
            "event": "approval_required",
            "ticket_id": ticket.ticket_id,
            "tool": tool_name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        logger.info(
            "[AUDIT][APPROVAL-REQUIRED] ticket=%s tool=%s user=%s tenant=%s",
            ticket.ticket_id, tool_name, sec_ctx.user_id, sec_ctx.tenant_id,
        )
        return ToolResult.approval_suspended(
            ticket=ticket.to_card(),
            message=f"High-risk operation '{tool_name}' suspended. Requires human approval ticket.",
            execution_time_ms=elapsed_ms,
        )

    async def execute(
        self,
        tool_name: str,
        arguments: Optional[Dict[str, Any]] = None,
        context: Optional[SecurityContext] = None,
    ) -> ToolResult:
        """
        Unified tool execution pipeline:
        1. Tool existence check
        2. Security context initialization
        3. Circuit breaker evaluation
        4. RBAC authorization gate (role x risk-tier matrix)
        5. L3 Hard Gate / Approval validation
        6. JSON Schema / Pydantic argument validation
        7. Pre-execution hooks
        8. Async invocation with timeout and exponential backoff retry
        9. Post-execution validation & hooks
       10. Trace event recording & ToolResult construction
        """
        start_time = time.perf_counter()
        if arguments is not None and not isinstance(arguments, dict):
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            return ToolResult.fail(
                error_message="Arguments must be a dictionary",
                error_code="INVALID_ARGUMENTS",
                execution_time_ms=elapsed_ms,
            )
        args = arguments if arguments is not None else {}
        # An identity-less call must not fall back to a permissive anonymous
        # context. Either the caller supplies a context, or this registry was
        # explicitly constructed with a default principal (test/batch harness).
        sec_ctx = context or self._default_security_context
        if sec_ctx is None:
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            logger.warning(
                "[AUDIT][NO-IDENTITY] Refused '%s': no SecurityContext supplied", tool_name
            )
            return ToolResult.fail(
                error_message=(
                    f"Tool '{tool_name}' requires an authenticated SecurityContext. "
                    "Refusing to execute an identity-less call."
                ),
                error_code="SECURITY_CONTEXT_REQUIRED",
                execution_time_ms=elapsed_ms,
            )

        # A context can be present but carry the anonymous sentinels (e.g. a bare
        # `SecurityContext()` built upstream when the gateway injected nothing).
        # Such a call cannot be tenant-scoped or audited, so refuse it too.
        if not sec_ctx.is_attributable:
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            logger.warning(
                "[AUDIT][NO-IDENTITY] Refused '%s': unattributable principal tenant=%r user=%r",
                tool_name, sec_ctx.tenant_id, sec_ctx.user_id,
            )
            return ToolResult.fail(
                error_message=(
                    f"Tool '{tool_name}' requires an identified principal. "
                    "Refusing to execute a call that carries no tenant or user identity."
                ),
                error_code="SECURITY_CONTEXT_REQUIRED",
                execution_time_ms=elapsed_ms,
            )

        trace_events: List[Dict[str, Any]] = []

        # 1. Existence check
        if tool_name not in self._tools:
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            return ToolResult.fail(
                error_message=f"Tool '{tool_name}' is not registered in DSH Registry",
                error_code="TOOL_NOT_FOUND",
                execution_time_ms=elapsed_ms,
            )

        contract = self._tools[tool_name]
        handler = self._handlers[tool_name]
        cb = self._circuit_breakers[tool_name]

        # 2. Circuit breaker check
        if not cb.allow_execution():
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            return ToolResult.fail(
                error_message=f"Tool '{tool_name}' circuit breaker is OPEN. Fast-failing execution.",
                error_code="CIRCUIT_OPEN",
                execution_time_ms=elapsed_ms,
            )

        # 3. RBAC authorization gate
        #
        # Runs BEFORE the approval gate on purpose: a role that can never invoke
        # this tool must be refused outright, not handed an approval ticket that
        # would fail at redemption anyway.
        try:
            check_tool_permission(
                tool_name=tool_name,
                risk_level=contract.risk_level.value,
                user_role=sec_ctx.role,
                custom_permissions=sec_ctx.permissions,
            )
        except InsufficientPermissionError as exc:
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            logger.warning(
                "[AUDIT][RBAC-DENY] user=%s tenant=%s role=%s tool=%s tier=%s verified=%s",
                sec_ctx.user_id,
                sec_ctx.tenant_id,
                sec_ctx.role,
                tool_name,
                contract.risk_level.value,
                sec_ctx.is_verified,
            )
            return ToolResult.fail(
                error_message=str(exc),
                error_code="PERMISSION_DENIED",
                execution_time_ms=elapsed_ms,
            )

        # 4. Input argument validation
        #
        # Ahead of the approval gate for two reasons: a structurally invalid
        # request should fail immediately rather than page a human to approve
        # something that cannot run, and the approval must bind to *normalized*
        # arguments so that re-submitting the same intent in a different but
        # equivalent encoding still matches the ticket.
        try:
            validated_args = contract.validate_input(args)
        except Exception as e:
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            return ToolResult.fail(
                error_message=f"Input validation error for tool '{tool_name}': {str(e)}",
                error_code="INVALID_ARGUMENTS",
                execution_time_ms=elapsed_ms,
            )

        # 5. L3 Approval Hard Gate check
        if contract.requires_approval or contract.risk_level == RiskLevel.L3:
            suspended = self._check_l3_approval(
                tool_name=tool_name,
                args=validated_args,
                contract=contract,
                sec_ctx=sec_ctx,
                trace_events=trace_events,
                start_time=start_time,
            )
            if suspended is not None:
                return suspended

        # 6. Run Pre-Execution Hooks
        for hook in self._before_hooks:
            try:
                await hook(tool_name, validated_args, sec_ctx)
            except Exception as e:
                logger.warning(f"Error in before_hook for tool '{tool_name}': {e}")

        # 7. Execution Loop with Retry & Timeout
        max_attempts = contract.max_retries + 1
        last_exception: Optional[Exception] = None
        result_data: Any = None
        success = False

        for attempt in range(max_attempts):
            attempt_start = time.perf_counter()
            try:
                trace_events.append({
                    "event": "tool_call_start",
                    "tool": tool_name,
                    "attempt": attempt + 1,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })

                raw_result = await asyncio.wait_for(
                    handler(validated_args, sec_ctx),
                    timeout=contract.timeout_seconds,
                )

                result_data = contract.validate_output(raw_result)
                success = True
                cb.record_success()

                trace_events.append({
                    "event": "tool_call_success",
                    "tool": tool_name,
                    "attempt": attempt + 1,
                    "duration_ms": (time.perf_counter() - attempt_start) * 1000.0,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })
                break

            except asyncio.TimeoutError as te:
                last_exception = te
                cb.record_failure()
                logger.warning(
                    f"Tool '{tool_name}' timed out after {contract.timeout_seconds}s (attempt {attempt+1}/{max_attempts})"
                )
                trace_events.append({
                    "event": "tool_call_timeout",
                    "tool": tool_name,
                    "attempt": attempt + 1,
                    "timeout_seconds": contract.timeout_seconds,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })

            except Exception as ex:
                last_exception = ex
                cb.record_failure()
                logger.warning(
                    f"Tool '{tool_name}' raised {type(ex).__name__}: {str(ex)} (attempt {attempt+1}/{max_attempts})"
                )
                trace_events.append({
                    "event": "tool_call_error",
                    "tool": tool_name,
                    "attempt": attempt + 1,
                    "error_type": type(ex).__name__,
                    "error": str(ex),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })

            # Exponential backoff between retries
            if attempt < max_attempts - 1:
                backoff = contract.retry_backoff_base * (2 ** attempt)
                await asyncio.sleep(backoff)

        elapsed_ms = (time.perf_counter() - start_time) * 1000.0

        if success:
            tool_result = ToolResult.ok(
                data=result_data,
                execution_time_ms=elapsed_ms,
                trace_events=trace_events,
            )
        else:
            is_timeout = isinstance(last_exception, asyncio.TimeoutError)
            err_code = "TIMEOUT_ERROR" if is_timeout else "EXECUTION_ERROR"
            err_msg = (
                f"Execution timed out after {contract.timeout_seconds}s"
                if is_timeout
                else f"Tool execution failed: {str(last_exception)}"
            )
            tool_result = ToolResult.fail(
                error_message=err_msg,
                error_code=err_code,
                execution_time_ms=elapsed_ms,
                trace_events=trace_events,
            )

        # 7. Run Post-Execution Hooks
        for hook in self._after_hooks:
            try:
                await hook(tool_name, validated_args, tool_result, sec_ctx)
            except Exception as e:
                logger.warning(f"Error in after_hook for tool '{tool_name}': {e}")

        return tool_result


# Global Tool Registry Singleton Instance
global_tool_registry = ToolRegistry()
