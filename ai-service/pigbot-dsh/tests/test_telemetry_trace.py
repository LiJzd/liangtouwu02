# -*- coding: utf-8 -*-
"""
PigBot DSH - Hierarchical Telemetry & SSE Trace Unit Tests
==========================================================
Tests:
1. Hierarchical TraceSpan creation, nesting, timing, and failure tracking.
2. TraceManager span tree aggregation and lifecycle management.
3. Real-time SSE streaming queues and subscriber broadcast.
4. Multi-session trace isolation and memory cleanup.
"""

import asyncio
import json
import os
import sys
import time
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
    from telemetry.trace import (
        SpanStatus,
        SpanType,
        TraceManager,
        TraceSpan,
    )
except ImportError:
    from pigbot_dsh.telemetry.trace import (
        SpanStatus,
        SpanType,
        TraceManager,
        TraceSpan,
    )


@pytest.fixture
def trace_manager():
    """Fresh TraceManager instance for testing."""
    return TraceManager()


# ============================================================================
# 1. Tests for TraceSpan Functionality
# ============================================================================

class TestTraceSpan:
    """Test suite for TraceSpan models."""

    def test_span_initialization_and_finish(self):
        span = TraceSpan(
            trace_id="tr_001",
            name="TestStep",
            span_type=SpanType.AGENT_STEP,
            attributes={"step": 1},
        )
        assert span.status == SpanStatus.RUNNING
        assert span.duration_ms == 0.0
        assert span.end_time is None

        time.sleep(0.01)  # small delay
        span.finish(status=SpanStatus.SUCCESS, attributes={"result": "ok"})

        assert span.status == SpanStatus.SUCCESS
        assert span.end_time is not None
        assert span.duration_ms >= 5.0
        assert span.attributes["result"] == "ok"

    def test_span_fail(self):
        span = TraceSpan(
            trace_id="tr_002",
            name="FailingTool",
            span_type=SpanType.TOOL_CALL,
        )
        span.fail(error_message="Network timeout", error_code="TIMEOUT")

        assert span.status == SpanStatus.ERROR
        assert span.attributes["error_message"] == "Network timeout"
        assert span.attributes["error_code"] == "TIMEOUT"

    def test_span_hierarchy_nesting(self):
        parent = TraceSpan(
            trace_id="tr_root",
            name="ParentStep",
            span_type=SpanType.AGENT_STEP,
        )
        child1 = TraceSpan(
            trace_id="tr_root",
            name="ToolCall1",
            span_type=SpanType.TOOL_CALL,
        )
        child2 = TraceSpan(
            trace_id="tr_root",
            name="ToolCall2",
            span_type=SpanType.TOOL_CALL,
        )

        parent.add_child(child1)
        parent.add_child(child2)

        assert len(parent.children) == 2
        assert child1.parent_span_id == parent.span_id
        assert child2.parent_span_id == parent.span_id

        tree = parent.to_dict()
        assert len(tree["children"]) == 2
        assert tree["children"][0]["name"] == "ToolCall1"


# ============================================================================
# 2. Tests for TraceManager & Tree Hierarchy
# ============================================================================

class TestTraceManagerHierarchy:
    """Test suite for TraceManager tree construction."""

    def test_start_trace_and_child_spans(self, trace_manager):
        t_id = "tr_man_001"
        sess_id = "sess_man_001"

        root = trace_manager.start_trace(
            trace_id=t_id,
            session_id=sess_id,
            tenant_id="tenant_jinhua",
            user_id="user_admin",
            prompt="查询环境",
        )
        assert root.trace_id == t_id
        assert root.attributes["tenant_id"] == "tenant_jinhua"

        # Add Step 1 span
        step1 = trace_manager.start_span(
            trace_id=t_id,
            name="Step 1: Reason",
            span_type=SpanType.AGENT_STEP,
            parent_span_id=root.span_id,
        )
        assert step1.parent_span_id == root.span_id

        # Add Tool span under Step 1
        tool1 = trace_manager.start_span(
            trace_id=t_id,
            name="Tool: query_today_environment",
            span_type=SpanType.TOOL_CALL,
            parent_span_id=step1.span_id,
        )
        assert tool1.parent_span_id == step1.span_id

        # Finish spans
        trace_manager.finish_span(tool1.span_id, status=SpanStatus.SUCCESS)
        trace_manager.finish_span(step1.span_id, status=SpanStatus.SUCCESS)
        trace_manager.finish_trace(t_id, status=SpanStatus.SUCCESS)

        tree = trace_manager.get_trace_tree(t_id)
        assert tree is not None
        assert tree["name"] == f"Turn [{sess_id}]"
        assert len(tree["children"]) == 1
        assert tree["children"][0]["name"] == "Step 1: Reason"
        assert len(tree["children"][0]["children"]) == 1
        assert tree["children"][0]["children"][0]["name"] == "Tool: query_today_environment"


# ============================================================================
# 3. Tests for SSE Broadcasting & Queue Streaming
# ============================================================================

class TestSSEBroadcasting:
    """Test suite for real-time SSE queues and event streaming."""

    @pytest.mark.asyncio
    async def test_sse_subscription_and_broadcast(self, trace_manager):
        sess_id = "sess_sse_001"
        queue = trace_manager.subscribe(sess_id)

        # Broadcast events
        await trace_manager.emit_sse_event(
            session_id=sess_id,
            event_type="thought",
            payload={"step": 1, "content": "Thinking about pig growth..."},
        )
        await trace_manager.emit_sse_event(
            session_id=sess_id,
            event_type="action",
            payload={"tool": "predict_pig_growth", "risk_level": "L1"},
        )
        await trace_manager.emit_sse_event(
            session_id=sess_id,
            event_type="final_answer",
            payload={"content": "Predicted weight: 45.8kg"},
        )

        msg1 = await asyncio.wait_for(queue.get(), timeout=1.0)
        msg2 = await asyncio.wait_for(queue.get(), timeout=1.0)
        msg3 = await asyncio.wait_for(queue.get(), timeout=1.0)

        assert "event: thought\n" in msg1
        assert "Thinking about pig growth..." in msg1

        assert "event: action\n" in msg2
        assert "predict_pig_growth" in msg2

        assert "event: final_answer\n" in msg3
        assert "Predicted weight: 45.8kg" in msg3

        # Unsubscribe
        trace_manager.unsubscribe(sess_id, queue)
        await trace_manager.emit_sse_event(
            session_id=sess_id,
            event_type="thought",
            payload={"step": 2, "content": "After unsubscribe"},
        )
        assert queue.empty()

    @pytest.mark.asyncio
    async def test_multiple_subscribers_receive_broadcast(self, trace_manager):
        sess_id = "sess_multi_sub"
        q1 = trace_manager.subscribe(sess_id)
        q2 = trace_manager.subscribe(sess_id)

        await trace_manager.emit_sse_event(
            session_id=sess_id,
            event_type="observation",
            payload={"tool": "env", "output": "22.5C"},
        )

        msg1 = await asyncio.wait_for(q1.get(), timeout=1.0)
        msg2 = await asyncio.wait_for(q2.get(), timeout=1.0)

        assert "22.5C" in msg1
        assert "22.5C" in msg2

        trace_manager.unsubscribe(sess_id, q1)
        trace_manager.unsubscribe(sess_id, q2)

    @pytest.mark.asyncio
    async def test_queue_full_non_blocking_eviction(self, trace_manager):
        """Verify that when subscriber queue fills up, emit does not block or crash."""
        sess_id = "sess_full_q"
        small_q = trace_manager.subscribe(sess_id, max_queue_size=2)

        # Emit 5 items into queue of size 2
        for i in range(5):
            await trace_manager.emit_sse_event(
                session_id=sess_id,
                event_type="thought",
                payload={"index": i},
            )

        # Should contain latest events
        items = []
        while not small_q.empty():
            items.append(small_q.get_nowait())

        assert len(items) <= 2
        trace_manager.unsubscribe(sess_id, small_q)


# ============================================================================
# 4. Tests for Multi-Session Isolation & Cleanup
# ============================================================================

class TestTraceIsolationAndCleanup:
    """Test suite for session isolation and memory cleanup."""

    def test_multi_session_trace_isolation(self, trace_manager):
        trace_manager.start_trace("tr_a1", "sess_A", prompt="A1")
        trace_manager.start_trace("tr_a2", "sess_A", prompt="A2")
        trace_manager.start_trace("tr_b1", "sess_B", prompt="B1")

        sess_a_traces = trace_manager.get_session_traces("sess_A")
        sess_b_traces = trace_manager.get_session_traces("sess_B")

        assert len(sess_a_traces) == 2
        assert len(sess_b_traces) == 1
        assert sess_a_traces[0]["trace_id"] == "tr_a1"
        assert sess_b_traces[0]["trace_id"] == "tr_b1"

    def test_cleanup_trace_and_session(self, trace_manager):
        trace_manager.start_trace("tr_clean", "sess_clean")
        trace_manager.start_span("tr_clean", "ChildSpan", SpanType.AGENT_STEP)

        assert trace_manager.get_trace_tree("tr_clean") is not None

        trace_manager.cleanup_session("sess_clean")
        assert trace_manager.get_trace_tree("tr_clean") is None
        assert len(trace_manager.get_session_traces("sess_clean")) == 0
