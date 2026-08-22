# -*- coding: utf-8 -*-
"""
PigBot DSH - Execution Context
==============================
Maintains immutable security context, session state, entity memory,
scratchpad trace collector, token budgeting, and step limits for DSH runtime.
"""

from __future__ import annotations

import copy
import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field

try:
    from ..tools.contracts import SecurityContext, ToolResult
except (ImportError, ValueError):
    from tools.contracts import SecurityContext, ToolResult

logger = logging.getLogger("pigbot_dsh.runtime.context")


class MaxIterationsExceededError(Exception):
    """Raised when the Agent Loop exceeds configured maximum iteration limit."""
    def __init__(self, step: int, max_steps: int):
        super().__init__(f"Agent Loop exceeded max iterations limit ({step} >= {max_steps})")
        self.step = step
        self.max_steps = max_steps


class TokenBudgetExceededError(Exception):
    """Raised when the Agent Loop exhausts its allocated token budget."""
    def __init__(self, used: int, budget: int):
        super().__init__(f"Agent token budget exceeded: {used} / {budget} tokens")
        self.used = used
        self.budget = budget


class ExecutionContext(BaseModel):
    """
    Stateful runtime execution context for a single conversation turn in DSH.
    """
    session_id: str = Field(..., description="会话标识符")
    trace_id: str = Field(
        default_factory=lambda: f"tr_{int(time.time() * 1000)}_{uuid.uuid4().hex[:6]}",
        description="全链路追踪 ID",
    )
    turn_id: str = Field(
        default_factory=lambda: f"turn_{int(time.time() * 1000)}",
        description="本轮对话唯一 ID",
    )
    prompt: str = Field(default="", description="用户原始提问")
    resolved_prompt: str = Field(default="", description="消解指代后的提问")
    security_context: SecurityContext = Field(
        default_factory=SecurityContext,
        description="网关注入的不可变安全上下文",
    )
    active_pig_id: Optional[str] = Field(default=None, description="当前聚焦的猪只耳标")
    active_pen_id: Optional[str] = Field(default=None, description="当前聚焦的栏舍编号")
    active_camera_id: Optional[str] = Field(default=None, description="当前聚焦的摄像头编号")
    pending_approval_ticket: Optional[Dict[str, Any]] = Field(default=None, description="挂起的 L3 审批工单")
    dialogue_history: List[Dict[str, str]] = Field(default_factory=list, description="近期历史对话轮次")
    scratchpad: List[Dict[str, Any]] = Field(default_factory=list, description="ReAct 思维与工具调用记录")
    current_step: int = Field(default=0, description="当前 ReAct 迭代步数")
    max_steps: int = Field(default=10, description="最大允许迭代步数")
    token_budget: int = Field(default=8192, description="本轮允许最大 Token 预算")
    tokens_used: int = Field(default=0, description="已消耗 Token 计数")
    final_answer: Optional[Dict[str, Any]] = Field(default=None, description="最终聚合回答内容")
    is_suspended: bool = Field(default=False, description="是否处于审批挂起状态")
    tool_execution_history: List[Dict[str, Any]] = Field(default_factory=list, description="已执行工具历史")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="执行附加上下文")

    model_config = ConfigDict(extra="ignore", arbitrary_types_allowed=True)

    def add_thought(self, thought: str, step: Optional[int] = None) -> Dict[str, Any]:
        """Record an LLM thought in the scratchpad."""
        entry = {
            "type": "thought",
            "step": step if step is not None else self.current_step,
            "content": thought,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        self.scratchpad.append(entry)
        return entry

    def add_action(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        risk_level: str = "L0",
        step: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Record a tool invocation action in the scratchpad."""
        entry = {
            "type": "action",
            "step": step if step is not None else self.current_step,
            "tool": tool_name,
            "arguments": copy.deepcopy(arguments),
            "risk_level": risk_level,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        self.scratchpad.append(entry)
        return entry

    def add_observation(
        self,
        tool_name: str,
        result: ToolResult,
        step: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Record tool observation / result in the scratchpad."""
        entry = {
            "type": "observation",
            "step": step if step is not None else self.current_step,
            "tool": tool_name,
            "success": result.success,
            "data": copy.deepcopy(result.data),
            "error_message": result.error_message,
            "error_code": result.error_code,
            "requires_approval": result.requires_approval,
            "approval_ticket": copy.deepcopy(result.approval_ticket),
            "execution_time_ms": result.execution_time_ms,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        self.scratchpad.append(entry)
        self.tool_execution_history.append(entry)
        return entry

    def increment_step(self, raise_on_exceed: bool = False) -> int:
        """
        Increment current ReAct step counter.
        Raises MaxIterationsExceededError if raise_on_exceed is True and limit is exceeded.
        """
        self.current_step += 1
        if self.current_step > self.max_steps:
            logger.warning(
                f"[DSH Context] Max steps exceeded ({self.current_step} > {self.max_steps}) "
                f"for session {self.session_id}"
            )
            if raise_on_exceed:
                raise MaxIterationsExceededError(self.current_step, self.max_steps)
        return self.current_step

    def record_token_usage(
        self,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        raise_on_exceed: bool = False,
    ) -> int:
        """
        Add used tokens and verify budget limit.
        """
        total = prompt_tokens + completion_tokens
        self.tokens_used += total
        if self.tokens_used > self.token_budget:
            logger.warning(
                f"[DSH Context] Token budget exceeded: {self.tokens_used} > {self.token_budget}"
            )
            if raise_on_exceed:
                raise TokenBudgetExceededError(self.tokens_used, self.token_budget)
        return self.tokens_used

    def is_budget_exhausted(self) -> bool:
        """Check whether token budget has been exhausted."""
        return self.tokens_used >= self.token_budget

    def set_active_entity(self, entity_type: str, entity_value: Optional[str]) -> None:
        """Update active entity in memory."""
        if entity_type == "pig":
            self.active_pig_id = entity_value
        elif entity_type == "pen":
            self.active_pen_id = entity_value
        elif entity_type == "camera":
            self.active_camera_id = entity_value

    def get_scratchpad_summary(self) -> str:
        """Generate a formatted textual summary of the scratchpad for prompts."""
        lines = []
        for entry in self.scratchpad:
            etype = entry.get("type")
            if etype == "thought":
                lines.append(f"Thought (Step {entry.get('step')}): {entry.get('content')}")
            elif etype == "action":
                lines.append(
                    f"Action (Step {entry.get('step')}): Tool '{entry.get('tool')}' with args {entry.get('arguments')}"
                )
            elif etype == "observation":
                status = "SUCCESS" if entry.get("success") else f"FAILED ({entry.get('error_code')})"
                lines.append(
                    f"Observation (Step {entry.get('step')}): [{status}] {entry.get('data') or entry.get('error_message')}"
                )
        return "\n".join(lines)
