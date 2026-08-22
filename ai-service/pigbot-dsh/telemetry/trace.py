# -*- coding: utf-8 -*-
"""
PigBot DSH - Hierarchical Trace Telemetry & SSE Broadcaster
===========================================================
Provides hierarchical span tracing (AgentStep, ToolCall, WorkflowExec,
ApprovalGate, FinalAnswer), timing metrics, multi-session isolation,
and real-time SSE event queuing & subscriber broadcasting.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Union
from pydantic import BaseModel, ConfigDict, Field

logger = logging.getLogger("pigbot_dsh.telemetry.trace")


class SpanType(str, Enum):
    """Types of spans supported in hierarchical telemetry."""
    ROOT = "root"
    AGENT_STEP = "agent_step"
    CONTEXT_RESOLUTION = "context_resolution"
    LLM_REASONING = "llm_reasoning"
    TOOL_CALL = "tool_call"
    WORKFLOW_EXEC = "workflow_exec"
    APPROVAL_GATE = "approval_gate"
    FINAL_ANSWER = "final_answer"
    ERROR = "error"


class SpanStatus(str, Enum):
    """Execution status of a trace span."""
    RUNNING = "running"
    SUCCESS = "success"
    ERROR = "error"
    SUSPENDED = "suspended"


class TraceSpan(BaseModel):
    """
    Hierarchical Trace Span representing an execution node in the Agent runtime.
    """
    span_id: str = Field(
        default_factory=lambda: f"span_{int(time.time() * 1000)}_{uuid.uuid4().hex[:6]}",
        description="Span 唯一标识",
    )
    trace_id: str = Field(..., description="所属 Trace ID")
    parent_span_id: Optional[str] = Field(default=None, description="父 Span ID")
    name: str = Field(..., description="Span 名称")
    span_type: SpanType = Field(default=SpanType.AGENT_STEP, description="Span 节点类型")
    start_time: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        description="开始时间 (ISO 8601 UTC)",
    )
    end_time: Optional[str] = Field(default=None, description="结束时间 (ISO 8601 UTC)")
    duration_ms: float = Field(default=0.0, description="执行耗时（毫秒）")
    status: SpanStatus = Field(default=SpanStatus.RUNNING, description="节点状态")
    attributes: Dict[str, Any] = Field(default_factory=dict, description="Span 属性与上下文")
    children: List[TraceSpan] = Field(default_factory=list, description="子 Span 节点列表")

    model_config = ConfigDict(extra="ignore")

    def finish(
        self,
        status: SpanStatus = SpanStatus.SUCCESS,
        attributes: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Finish the span and calculate duration."""
        self.status = status
        self.end_time = datetime.now(timezone.utc).isoformat()
        if attributes:
            self.attributes.update(attributes)

        # Calculate duration in milliseconds
        try:
            t0 = datetime.fromisoformat(self.start_time)
            t1 = datetime.fromisoformat(self.end_time)
            self.duration_ms = max(0.0, (t1 - t0).total_seconds() * 1000.0)
        except Exception:
            pass

    def fail(
        self,
        error_message: str,
        error_code: Optional[str] = "EXECUTION_ERROR",
        attributes: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Mark span as failed with error details."""
        attrs = attributes or {}
        attrs["error_message"] = error_message
        attrs["error_code"] = error_code
        self.finish(status=SpanStatus.ERROR, attributes=attrs)

    def add_child(self, child_span: TraceSpan) -> None:
        """Add a nested child span."""
        child_span.parent_span_id = self.span_id
        child_span.trace_id = self.trace_id
        self.children.append(child_span)

    def to_dict(self) -> Dict[str, Any]:
        """Convert span tree to recursive dictionary."""
        return self.model_dump()


class TraceManager:
    """
    Central Trace Manager and SSE Event Broadcaster.
    Maintains hierarchical traces, handles real-time streaming queues,
    and isolates trace states across sessions.
    """

    def __init__(self):
        self._traces: Dict[str, TraceSpan] = {}  # trace_id -> root span
        self._spans: Dict[str, TraceSpan] = {}  # span_id -> span
        self._session_traces: Dict[str, List[str]] = {}  # session_id -> list of trace_ids
        self._subscribers: Dict[str, List[asyncio.Queue]] = {}  # session_id -> list of SSE queues
        self._lock = asyncio.Lock()

    def start_trace(
        self,
        trace_id: str,
        session_id: str,
        tenant_id: str = "default_tenant",
        user_id: str = "anonymous_user",
        prompt: str = "",
        attributes: Optional[Dict[str, Any]] = None,
    ) -> TraceSpan:
        """
        Start a new root trace for a conversation turn.
        """
        attrs: Dict[str, Any] = {
            "session_id": session_id,
            "tenant_id": tenant_id,
            "user_id": user_id,
            "prompt": prompt,
        }
        if attributes:
            attrs.update(attributes)

        root_span = TraceSpan(
            trace_id=trace_id,
            name=f"Turn [{session_id}]",
            span_type=SpanType.ROOT,
            attributes=attrs,
        )

        self._traces[trace_id] = root_span
        self._spans[root_span.span_id] = root_span

        if session_id not in self._session_traces:
            self._session_traces[session_id] = []
        self._session_traces[session_id].append(trace_id)

        return root_span

    def start_span(
        self,
        trace_id: str,
        name: str,
        span_type: SpanType,
        parent_span_id: Optional[str] = None,
        attributes: Optional[Dict[str, Any]] = None,
    ) -> TraceSpan:
        """
        Create and start a child span within a trace.
        """
        span = TraceSpan(
            trace_id=trace_id,
            parent_span_id=parent_span_id,
            name=name,
            span_type=span_type,
            attributes=attributes or {},
        )

        self._spans[span.span_id] = span

        if parent_span_id and parent_span_id in self._spans:
            parent = self._spans[parent_span_id]
            parent.add_child(span)
        elif trace_id in self._traces:
            # Attach to root span
            self._traces[trace_id].add_child(span)

        return span

    def finish_span(
        self,
        span_id: str,
        status: SpanStatus = SpanStatus.SUCCESS,
        attributes: Optional[Dict[str, Any]] = None,
    ) -> Optional[TraceSpan]:
        """
        Finish an active span by span_id.
        """
        span = self._spans.get(span_id)
        if span:
            span.finish(status=status, attributes=attributes)
        return span

    def fail_span(
        self,
        span_id: str,
        error_message: str,
        error_code: Optional[str] = "EXECUTION_ERROR",
        attributes: Optional[Dict[str, Any]] = None,
    ) -> Optional[TraceSpan]:
        """
        Fail an active span by span_id with error details.
        """
        span = self._spans.get(span_id)
        if span:
            span.fail(error_message=error_message, error_code=error_code, attributes=attributes)
        return span

    def finish_trace(
        self,
        trace_id: str,
        status: SpanStatus = SpanStatus.SUCCESS,
        attributes: Optional[Dict[str, Any]] = None,
    ) -> Optional[TraceSpan]:
        """
        Finish the root trace and update overall duration.
        """
        root_span = self._traces.get(trace_id)
        if root_span:
            root_span.finish(status=status, attributes=attributes)
        return root_span

    def get_root_span(self, trace_id: str) -> Optional[TraceSpan]:
        """Get root span for a given trace_id."""
        return self._traces.get(trace_id)

    def get_trace_tree(self, trace_id: str) -> Optional[Dict[str, Any]]:
        """Return full hierarchical JSON tree of a trace."""
        root = self._traces.get(trace_id)
        return root.to_dict() if root else None

    def get_session_traces(self, session_id: str) -> List[Dict[str, Any]]:
        """Get all trace trees for a session."""
        trace_ids = self._session_traces.get(session_id, [])
        trees = []
        for tid in trace_ids:
            t = self.get_trace_tree(tid)
            if t:
                trees.append(t)
        return trees

    def subscribe(self, session_id: str, max_queue_size: int = 200) -> asyncio.Queue:
        """
        Register a new subscriber queue for real-time SSE event streaming.
        """
        queue: asyncio.Queue = asyncio.Queue(maxsize=max_queue_size)
        if session_id not in self._subscribers:
            self._subscribers[session_id] = []
        self._subscribers[session_id].append(queue)
        logger.debug(f"Subscribed queue {id(queue)} to session '{session_id}'")
        return queue

    def unsubscribe(self, session_id: str, queue: asyncio.Queue) -> None:
        """
        Remove a subscriber queue from a session.
        """
        if session_id in self._subscribers:
            if queue in self._subscribers[session_id]:
                self._subscribers[session_id].remove(queue)
                logger.debug(f"Unsubscribed queue {id(queue)} from session '{session_id}'")
            if not self._subscribers[session_id]:
                del self._subscribers[session_id]

    async def emit_sse_event(
        self,
        session_id: str,
        event_type: str,
        payload: Dict[str, Any],
    ) -> None:
        """
        Broadcast SSE formatted event to all active subscriber queues of a session.
        """
        queues = self._subscribers.get(session_id, [])
        if not queues:
            return

        sse_msg = self.format_sse_message(event_type, payload)

        for q in list(queues):
            try:
                if q.full():
                    # Evict oldest item if queue is full
                    try:
                        q.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                q.put_nowait(sse_msg)
            except Exception as e:
                logger.warning(f"Error emitting SSE event to queue {id(q)}: {e}")

    @staticmethod
    def format_sse_message(event_type: str, payload: Dict[str, Any]) -> str:
        """
        Format event type and payload according to SSE standard.
        """
        json_data = json.dumps(payload, ensure_ascii=False)
        return f"event: {event_type}\ndata: {json_data}\n\n"

    def cleanup_trace(self, trace_id: str) -> None:
        """Clean up memory for a completed trace."""
        root = self._traces.pop(trace_id, None)
        if root:
            # Recursively remove child spans from index
            def _remove_spans(span: TraceSpan):
                self._spans.pop(span.span_id, None)
                for child in span.children:
                    _remove_spans(child)
            _remove_spans(root)

    def cleanup_session(self, session_id: str) -> None:
        """Clean up all traces and queues for a session."""
        trace_ids = self._session_traces.pop(session_id, [])
        for tid in trace_ids:
            self.cleanup_trace(tid)
        self._subscribers.pop(session_id, None)


# Global default instance
global_trace_manager = TraceManager()
