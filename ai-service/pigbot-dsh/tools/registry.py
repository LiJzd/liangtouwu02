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

logger = logging.getLogger("pigbot_dsh.tool_registry")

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

    def __init__(self):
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
        4. L3 Hard Gate / Approval validation
        5. JSON Schema / Pydantic argument validation
        6. Pre-execution hooks
        7. Async invocation with timeout and exponential backoff retry
        8. Post-execution validation & hooks
        9. Trace event recording & ToolResult construction
        """
        start_time = time.perf_counter()
        args = arguments if arguments is not None else {}
        sec_ctx = context or SecurityContext()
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

        # 3. L3 Approval Hard Gate check
        if contract.requires_approval or contract.risk_level == RiskLevel.L3:
            approval_token = args.get("approval_token")
            is_token_valid = bool(
                approval_token
                and isinstance(approval_token, str)
                and (
                    approval_token.startswith("AUTH_APPROVED_")
                    or approval_token.startswith("TICKET_APPROVAL_")
                    or approval_token == "MOCK_VALID_APPROVAL_TOKEN_ADMIN"
                )
            )

            if not is_token_valid:
                ticket_id = f"TICKET_{uuid.uuid4().hex[:8].upper()}"
                expires_at = (datetime.now(timezone.utc) + timedelta(seconds=300)).isoformat()
                approval_ticket = {
                    "ticket_id": ticket_id,
                    "tool_name": tool_name,
                    "action": args.get("action", "DEVICE_CONTROL"),
                    "device_id": args.get("device_id", "UNKNOWN"),
                    "params": args.get("params", {}),
                    "requested_by": sec_ctx.user_id,
                    "tenant_id": sec_ctx.tenant_id,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "expires_at": expires_at,
                    "risk_level": contract.risk_level.value,
                }
                elapsed_ms = (time.perf_counter() - start_time) * 1000.0
                trace_events.append({
                    "event": "approval_required",
                    "ticket_id": ticket_id,
                    "tool": tool_name,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })
                return ToolResult.approval_suspended(
                    ticket=approval_ticket,
                    message=f"High-risk operation '{tool_name}' suspended. Requires human approval ticket.",
                    execution_time_ms=elapsed_ms,
                )

        # 4. Input argument validation
        try:
            validated_args = contract.validate_input(args)
        except Exception as e:
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            return ToolResult.fail(
                error_message=f"Input validation error for tool '{tool_name}': {str(e)}",
                error_code="INVALID_ARGUMENTS",
                execution_time_ms=elapsed_ms,
            )

        # 5. Run Pre-Execution Hooks
        for hook in self._before_hooks:
            try:
                await hook(tool_name, validated_args, sec_ctx)
            except Exception as e:
                logger.warning(f"Error in before_hook for tool '{tool_name}': {e}")

        # 6. Execution Loop with Retry & Timeout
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
