# -*- coding: utf-8 -*-
"""
PigBot DSH - Telemetry & Tracing Subsystem
==========================================
Exports TraceSpan, TraceManager, SpanType, SpanStatus, and global_trace_manager.
"""

try:
    from .trace import (
        SpanStatus,
        SpanType,
        TraceManager,
        TraceSpan,
        global_trace_manager,
    )
except (ImportError, ValueError):
    from telemetry.trace import (
        SpanStatus,
        SpanType,
        TraceManager,
        TraceSpan,
        global_trace_manager,
    )

__all__ = [
    "SpanStatus",
    "SpanType",
    "TraceManager",
    "TraceSpan",
    "global_trace_manager",
]
