# -*- coding: utf-8 -*-
"""
PigBot DSH - Server-Sent Events (SSE) Protocol Adapter
======================================================
Encodes real-time DSH runtime execution events (thought, action, observation,
approval_required, final_answer, curve_data) into standard SSE protocol chunks
for frontend consumption (e.g. PigBot.vue trace drawer and thinking chain).
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from enum import Enum
from typing import Any, AsyncGenerator, Dict, List, Optional, Union
from pydantic import BaseModel, ConfigDict, Field

logger = logging.getLogger("pigbot_dsh.adapters.sse")


class SSEEvent(str, Enum):
    THOUGHT = "thought"
    ACTION = "action"
    OBSERVATION = "observation"
    APPROVAL_REQUIRED = "approval_required"
    FINAL_ANSWER_CHUNK = "final_answer_chunk"
    FINAL_ANSWER = "final_answer"
    CURVE_DATA = "curve_data"
    CARD_DATA = "card_data"
    ERROR = "error"
    END = "end"


def format_sse_chunk(event: Union[SSEEvent, str], data: Union[Dict[str, Any], str, BaseModel]) -> str:
    """
    Formats a single SSE chunk with standard `event:` and `data:` fields.
    Ensures UTF-8 encoding without ASCII escaping.
    """
    event_name = event.value if isinstance(event, SSEEvent) else str(event)
    
    if isinstance(data, BaseModel):
        payload_str = data.model_dump_json()
    elif isinstance(data, (dict, list)):
        payload_str = json.dumps(data, ensure_ascii=False)
    else:
        payload_str = str(data)

    return f"event: {event_name}\ndata: {payload_str}\n\n"


class SSEStreamEncoder:
    """
    Stateful helper to encode agent runtime lifecycle steps into SSE events.
    """
    def __init__(self, session_id: str, trace_id: str):
        self.session_id = session_id
        self.trace_id = trace_id
        self.step_counter = 0

    def encode_thought(self, content: str, step: Optional[int] = None) -> str:
        s = step if step is not None else self.step_counter
        self.step_counter += 1
        return format_sse_chunk(
            SSEEvent.THOUGHT,
            {
                "step": s,
                "content": content,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "trace_id": self.trace_id,
            },
        )

    def encode_action(self, tool_name: str, arguments: Dict[str, Any], risk_level: str = "L0") -> str:
        return format_sse_chunk(
            SSEEvent.ACTION,
            {
                "tool": tool_name,
                "arguments": arguments,
                "risk_level": risk_level,
                "trace_id": self.trace_id,
            },
        )

    def encode_observation(self, tool_name: str, result_data: Any, status: str = "success") -> str:
        return format_sse_chunk(
            SSEEvent.OBSERVATION,
            {
                "tool": tool_name,
                "output": result_data,
                "status": status,
                "trace_id": self.trace_id,
            },
        )

    def encode_approval_required(self, ticket: Dict[str, Any]) -> str:
        return format_sse_chunk(
            SSEEvent.APPROVAL_REQUIRED,
            {
                "ticket_id": ticket.get("ticket_id"),
                "action": ticket.get("action"),
                "parameters": ticket.get("parameters", {}),
                "expires_at": ticket.get("expires_at"),
                "trace_id": self.trace_id,
            },
        )

    def encode_final_answer(
        self,
        content: str,
        cards: Optional[List[Dict[str, Any]]] = None,
        curve_data: Optional[Dict[str, Any]] = None,
    ) -> str:
        payload = {
            "content": content,
            "cards": cards or [],
            "curve_data": curve_data,
            "trace_id": self.trace_id,
            "session_id": self.session_id,
        }
        return format_sse_chunk(SSEEvent.FINAL_ANSWER, payload)

    def encode_error(self, error_code: str, message: str) -> str:
        return format_sse_chunk(
            SSEEvent.ERROR,
            {
                "error_code": error_code,
                "message": message,
                "trace_id": self.trace_id,
            },
        )

    def encode_end(self, status: str = "completed") -> str:
        return format_sse_chunk(SSEEvent.END, {"status": status, "trace_id": self.trace_id})


async def build_sse_response_stream(
    agent_turn_generator: AsyncGenerator[Dict[str, Any], None],
    session_id: str,
    trace_id: str,
) -> AsyncGenerator[str, None]:
    """
    Consumes dictionary events from DSH agent stream generator and yields SSE wire-formatted strings.
    """
    encoder = SSEStreamEncoder(session_id=session_id, trace_id=trace_id)
    try:
        async for event in agent_turn_generator:
            etype = event.get("type", "thought")
            payload = event.get("data", event)

            if etype == "thought":
                yield encoder.encode_thought(payload.get("content", str(payload)))
            elif etype == "action":
                yield encoder.encode_action(
                    tool_name=payload.get("tool_name", payload.get("tool", "")),
                    arguments=payload.get("arguments", payload.get("args", {})),
                    risk_level=payload.get("risk_level", "L0"),
                )
            elif etype == "observation":
                yield encoder.encode_observation(
                    tool_name=payload.get("tool_name", payload.get("tool", "")),
                    result_data=payload.get("result", payload.get("output", "")),
                    status=payload.get("status", "success"),
                )
            elif etype == "approval_required":
                yield encoder.encode_approval_required(payload)
            elif etype == "final_answer":
                yield encoder.encode_final_answer(
                    content=payload.get("content", ""),
                    cards=payload.get("cards"),
                    curve_data=payload.get("curve_data"),
                )
            elif etype == "error":
                yield encoder.encode_error(
                    error_code=payload.get("error_code", "INTERNAL_ERROR"),
                    message=payload.get("message", "An unexpected error occurred"),
                )
        yield encoder.encode_end(status="completed")
    except Exception as e:
        logger.exception("Error in SSE response stream")
        yield encoder.encode_error(error_code="STREAM_EXCEPTION", message=str(e))
        yield encoder.encode_end(status="failed")
