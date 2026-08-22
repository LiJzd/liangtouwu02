# -*- coding: utf-8 -*-
"""
PigBot DSH - Session Event Log (Immutable Event Store)
======================================================
Provides append-only immutable JSONL persistence with full serialization,
deserialization, concurrent write safety, and session querying.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
import uuid
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
from pydantic import BaseModel, ConfigDict, Field

logger = logging.getLogger("pigbot_dsh.session.event_log")


class SessionEventType(str, Enum):
    """Enumeration of standard immutable DSH session events."""
    SESSION_START = "SESSION_START"
    USER_INPUT = "USER_INPUT"
    STATE_ENTITY_EXTRACTED = "STATE_ENTITY_EXTRACTED"
    THINKING_STEP = "THINKING_STEP"
    TOOL_INVOKED = "TOOL_INVOKED"
    TOOL_RESULT_OBSERVED = "TOOL_RESULT_OBSERVED"
    APPROVAL_SUSPENDED = "APPROVAL_SUSPENDED"
    APPROVAL_RESOLVED = "APPROVAL_RESOLVED"
    APPROVAL_EXPIRED = "APPROVAL_EXPIRED"
    AGENT_FINAL_ANSWER = "AGENT_FINAL_ANSWER"
    ERROR = "ERROR"


class SessionEvent(BaseModel):
    """
    Immutable Session Event Contract.
    Every interaction, tool execution, and state change produces an immutable event record.
    """
    event_id: str = Field(
        default_factory=lambda: f"evt_{int(time.time() * 1000)}_{uuid.uuid4().hex[:6]}",
        description="事件唯一ID",
    )
    session_id: str = Field(..., description="会话标识符")
    trace_id: str = Field(..., description="链路追踪ID")
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        description="事件发生时间 (ISO 8601 UTC)",
    )
    event_type: str = Field(..., description="事件类型")
    payload: Dict[str, Any] = Field(default_factory=dict, description="事件有效载荷")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="元数据")

    model_config = ConfigDict(extra="ignore")

    def to_json(self) -> str:
        """Serialize event to single-line JSON string."""
        return json.dumps(self.model_dump(), ensure_ascii=False)

    @classmethod
    def from_json(cls, json_str: str) -> "SessionEvent":
        """Deserialize event from JSON string."""
        data = json.loads(json_str)
        return cls.model_validate(data)


class SessionEventLog:
    """
    Append-only JSONL event log for PigBot DSH sessions.
    Guarantees thread-safe and coroutine-safe disk persistence.
    """

    def __init__(self, storage_dir: Optional[str] = None):
        if storage_dir is None:
            # Default to storage directory under ai-service/data/dsh_sessions
            base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            self.storage_dir = os.path.join(base_dir, "data", "dsh_sessions")
        else:
            self.storage_dir = os.path.abspath(storage_dir)

        os.makedirs(self.storage_dir, exist_ok=True)
        self._locks: Dict[str, asyncio.Lock] = {}
        self._global_lock = asyncio.Lock()

    def _get_session_lock(self, session_id: str) -> asyncio.Lock:
        """Get or create per-session lock to prevent write collisions."""
        if session_id not in self._locks:
            self._locks[session_id] = asyncio.Lock()
        return self._locks[session_id]

    def _get_log_path(self, session_id: str) -> str:
        """Get file path for session JSONL log."""
        # Sanitize session_id to avoid path traversal
        safe_id = "".join(c for c in session_id if c.isalnum() or c in ("-", "_"))
        if not safe_id:
            safe_id = "default_session"
        return os.path.join(self.storage_dir, f"{safe_id}.jsonl")

    async def append_event(
        self,
        session_id: str,
        event_type: Union[SessionEventType, str],
        payload: Dict[str, Any],
        trace_id: str,
        metadata: Optional[Dict[str, Any]] = None,
        event_id: Optional[str] = None,
    ) -> SessionEvent:
        """
        Append a new immutable event to session JSONL log file asynchronously.
        """
        etype_str = event_type.value if isinstance(event_type, SessionEventType) else str(event_type)
        event_kwargs: Dict[str, Any] = {
            "session_id": session_id,
            "trace_id": trace_id,
            "event_type": etype_str,
            "payload": payload,
            "metadata": metadata or {},
        }
        if event_id:
            event_kwargs["event_id"] = event_id

        event = SessionEvent(**event_kwargs)
        log_path = self._get_log_path(session_id)
        lock = self._get_session_lock(session_id)

        async with lock:
            line = event.to_json() + "\n"
            # Asynchronously write to file
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(None, self._write_line_sync, log_path, line)

        return event

    def _write_line_sync(self, path: str, line: str) -> None:
        """Synchronous write helper executed in thread pool."""
        with open(path, "a", encoding="utf-8") as f:
            f.write(line)
            f.flush()

    async def get_events(self, session_id: str) -> List[SessionEvent]:
        """
        Read all historical events for a given session in chronological order.
        """
        log_path = self._get_log_path(session_id)
        if not os.path.exists(log_path):
            return []

        lock = self._get_session_lock(session_id)
        async with lock:
            loop = asyncio.get_running_loop()
            lines = await loop.run_in_executor(None, self._read_lines_sync, log_path)

        events: List[SessionEvent] = []
        for idx, line in enumerate(lines):
            line_str = line.strip()
            if not line_str:
                continue
            try:
                event = SessionEvent.from_json(line_str)
                events.append(event)
            except Exception as e:
                logger.warning(
                    f"Corrupted or invalid event at line {idx+1} in {log_path}: {e}"
                )
        return events

    def _read_lines_sync(self, path: str) -> List[str]:
        """Synchronous read helper executed in thread pool."""
        with open(path, "r", encoding="utf-8") as f:
            return f.readlines()

    async def get_recent_events(self, session_id: str, limit: int = 20) -> List[SessionEvent]:
        """
        Get the most recent N events for a session.
        """
        events = await self.get_events(session_id)
        if len(events) <= limit:
            return events
        return events[-limit:]

    async def list_sessions(self) -> List[str]:
        """
        List all active session IDs stored in the directory.
        """
        if not os.path.exists(self.storage_dir):
            return []
        sessions = []
        for filename in os.listdir(self.storage_dir):
            if filename.endswith(".jsonl"):
                sessions.append(filename[:-6])
        return sorted(sessions)

    async def clear_session(self, session_id: str) -> bool:
        """
        Clear/delete the log file for a specific session.
        """
        log_path = self._get_log_path(session_id)
        lock = self._get_session_lock(session_id)
        async with lock:
            if os.path.exists(log_path):
                loop = asyncio.get_running_loop()
                await loop.run_in_executor(None, os.remove, log_path)
                return True
        return False

    async def export_session_json(self, session_id: str) -> str:
        """
        Export all session events as formatted JSON list.
        """
        events = await self.get_events(session_id)
        data = [e.model_dump() for e in events]
        return json.dumps(data, ensure_ascii=False, indent=2)


# Global default instance
global_session_event_log = SessionEventLog()
