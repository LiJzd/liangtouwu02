# -*- coding: utf-8 -*-
"""
PigBot DSH - Session Event Log & State Recovery Unit Tests
==========================================================
Tests:
1. Append-only JSONL persistence and serialization.
2. Concurrent write safety across coroutines.
3. State reconstruction from event logs.
4. Pronoun and anaphora resolution ("它", "这头猪", "那个舍").
5. Entity switching across multi-turn dialogues.
6. Chinese numeral normalization and resilience against corrupted log lines.
"""

import asyncio
import json
import os
import sys
import shutil
import tempfile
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
    from session.event_log import (
        SessionEvent,
        SessionEventLog,
        SessionEventType,
    )
    from session.state_recovery import (
        EntityResolutionResult,
        SessionState,
        SessionStateRecoveryEngine,
        standardize_pen_id,
        standardize_pig_id,
    )
except ImportError:
    from pigbot_dsh.session.event_log import (
        SessionEvent,
        SessionEventLog,
        SessionEventType,
    )
    from pigbot_dsh.session.state_recovery import (
        EntityResolutionResult,
        SessionState,
        SessionStateRecoveryEngine,
        standardize_pen_id,
        standardize_pig_id,
    )


@pytest.fixture
def temp_session_dir():
    """Create a temporary directory for session test files."""
    tmp_dir = tempfile.mkdtemp(prefix="pigbot_test_sessions_")
    yield tmp_dir
    shutil.rmtree(tmp_dir, ignore_errors=True)


@pytest.fixture
def session_event_log(temp_session_dir):
    """Clean SessionEventLog instance backed by temp directory."""
    return SessionEventLog(storage_dir=temp_session_dir)


@pytest.fixture
def recovery_engine(session_event_log):
    """SessionStateRecoveryEngine with test event log."""
    return SessionStateRecoveryEngine(event_log=session_event_log)


# ============================================================================
# 1. Tests for SessionEventLog Persistence & Concurrency
# ============================================================================

class TestSessionEventLogPersistence:
    """Test suite for append-only JSONL event store."""

    @pytest.mark.asyncio
    async def test_append_and_retrieve_events(self, session_event_log):
        sess_id = "sess_test_001"
        trace_id = "tr_001"

        # 1. Append SESSION_START
        evt1 = await session_event_log.append_event(
            session_id=sess_id,
            event_type=SessionEventType.SESSION_START,
            payload={"tenant_id": "tenant_jinhua", "user_id": "farmer_li"},
            trace_id=trace_id,
        )
        assert evt1.event_type == "SESSION_START"
        assert evt1.payload["tenant_id"] == "tenant_jinhua"

        # 2. Append USER_INPUT
        evt2 = await session_event_log.append_event(
            session_id=sess_id,
            event_type=SessionEventType.USER_INPUT,
            payload={"text": "5号猪今天长势怎么样？"},
            trace_id=trace_id,
        )
        assert evt2.event_type == "USER_INPUT"

        # 3. Retrieve events
        events = await session_event_log.get_events(sess_id)
        assert len(events) == 2
        assert events[0].event_type == "SESSION_START"
        assert events[1].event_type == "USER_INPUT"

    @pytest.mark.asyncio
    async def test_get_recent_events_limit(self, session_event_log):
        sess_id = "sess_test_recent"
        for i in range(15):
            await session_event_log.append_event(
                session_id=sess_id,
                event_type=SessionEventType.USER_INPUT,
                payload={"text": f"Message {i}"},
                trace_id="tr_seq",
            )

        recent_5 = await session_event_log.get_recent_events(sess_id, limit=5)
        assert len(recent_5) == 5
        assert recent_5[0].payload["text"] == "Message 10"
        assert recent_5[-1].payload["text"] == "Message 14"

    @pytest.mark.asyncio
    async def test_list_and_clear_sessions(self, session_event_log):
        await session_event_log.append_event("session_a", "USER_INPUT", {"t": 1}, "tr_a")
        await session_event_log.append_event("session_b", "USER_INPUT", {"t": 2}, "tr_b")

        sessions = await session_event_log.list_sessions()
        assert "session_a" in sessions
        assert "session_b" in sessions

        # Clear session_a
        cleared = await session_event_log.clear_session("session_a")
        assert cleared is True
        sessions_after = await session_event_log.list_sessions()
        assert "session_a" not in sessions_after
        assert "session_b" in sessions_after

    @pytest.mark.asyncio
    async def test_concurrent_writes_thread_safety(self, session_event_log):
        """Verify that concurrent writes to the same session log do not corrupt JSONL."""
        sess_id = "sess_concurrent_test"
        tasks = []
        for i in range(50):
            tasks.append(
                session_event_log.append_event(
                    session_id=sess_id,
                    event_type=SessionEventType.USER_INPUT,
                    payload={"index": i, "content": f"Concurrent message {i}"},
                    trace_id="tr_concurrent",
                )
            )

        await asyncio.gather(*tasks)

        events = await session_event_log.get_events(sess_id)
        assert len(events) == 50
        indices = {e.payload["index"] for e in events}
        assert len(indices) == 50

    @pytest.mark.asyncio
    async def test_corrupted_jsonl_line_resilience(self, session_event_log, temp_session_dir):
        """Verify engine gracefully skips corrupted lines without crashing."""
        sess_id = "sess_corrupted"
        log_path = os.path.join(temp_session_dir, f"{sess_id}.jsonl")

        with open(log_path, "w", encoding="utf-8") as f:
            f.write(json.dumps({"event_type": "SESSION_START", "payload": {"tenant_id": "t1"}, "session_id": sess_id, "trace_id": "tr1"}) + "\n")
            f.write("CORRUPTED_NON_JSON_LINE\n")
            f.write(json.dumps({"event_type": "USER_INPUT", "payload": {"text": "hello"}, "session_id": sess_id, "trace_id": "tr1"}) + "\n")

        events = await session_event_log.get_events(sess_id)
        assert len(events) == 2
        assert events[0].event_type == "SESSION_START"
        assert events[1].event_type == "USER_INPUT"


# ============================================================================
# 2. Tests for Entity Normalization & Chinese Numerals
# ============================================================================

class TestEntityStandardization:
    """Test standardization of pig and pen IDs."""

    def test_standardize_pig_id(self):
        assert standardize_pig_id("5号猪") == "PIG005"
        assert standardize_pig_id("五号猪") == "PIG005"
        assert standardize_pig_id("12号猪") == "PIG012"
        assert standardize_pig_id("PIG001") == "PIG001"
        assert standardize_pig_id("pig002") == "PIG002"
        assert standardize_pig_id("LTW-003") == "LTW-003"
        assert standardize_pig_id("JIN-HUA-PIG-42") == "JIN-HUA-PIG-42"

    def test_standardize_pen_id(self):
        assert standardize_pen_id("3号舍") == "PEN_03"
        assert standardize_pen_id("三号舍") == "PEN_03"
        assert standardize_pen_id("01 扇区") == "PEN_01"
        assert standardize_pen_id("PEN_03") == "PEN_03"
        assert standardize_pen_id("BARN_A") == "BARN_A"


# ============================================================================
# 3. Tests for Multi-Turn State Recovery & Pronoun Resolution
# ============================================================================

class TestStateRecoveryAndAnaphoraResolution:
    """Test multi-turn state reconstruction and pronoun resolution."""

    @pytest.mark.asyncio
    async def test_empty_session_state_recovery(self, recovery_engine):
        state = await recovery_engine.reconstruct_state("sess_non_existent", "tenant_a", "user_a")
        assert state.session_id == "sess_non_existent"
        assert state.tenant_id == "tenant_a"
        assert state.user_id == "user_a"
        assert state.active_pig_id is None
        assert state.active_pen_id is None
        assert len(state.recent_dialogue_turns) == 0

    @pytest.mark.asyncio
    async def test_explicit_entity_extraction(self, recovery_engine, session_event_log):
        sess_id = "sess_explicit"
        prompt = "请帮我查一下3号舍的5号猪目前的体重情况"

        state, res = await recovery_engine.recover_and_resolve(sess_id, prompt)
        assert res.active_pig_id == "PIG005"
        assert res.active_pen_id == "PEN_03"
        assert state.active_pig_id == "PIG005"
        assert state.active_pen_id == "PEN_03"

    @pytest.mark.asyncio
    async def test_multi_turn_pronoun_resolution(self, recovery_engine, session_event_log):
        sess_id = "sess_multi_turn_anaphora"
        trace_id = "tr_multi"

        # Turn 1: User specifies 5号猪
        await session_event_log.append_event(
            sess_id,
            SessionEventType.STATE_ENTITY_EXTRACTED,
            {"entities": {"active_pig_id": "PIG005", "active_pen_id": "PEN_03"}},
            trace_id,
        )
        await session_event_log.append_event(
            sess_id,
            SessionEventType.USER_INPUT,
            {"text": "5号猪长势怎么样？"},
            trace_id,
        )
        await session_event_log.append_event(
            sess_id,
            SessionEventType.AGENT_FINAL_ANSWER,
            {"reply": "5号猪当前体重 42.5kg，长势良好。"},
            trace_id,
        )

        # Turn 2: User refers to pig using "它" (pronoun)
        prompt_turn_2 = "它未来几天能长几斤？"
        state_2, res_2 = await recovery_engine.recover_and_resolve(sess_id, prompt_turn_2)

        assert res_2.is_anaphora_resolved is True
        assert res_2.active_pig_id == "PIG005"
        assert res_2.switched_entity is False
        assert len(res_2.anaphora_details) >= 1
        assert res_2.anaphora_details[0]["token"] == "它"
        assert res_2.anaphora_details[0]["resolved_to"] == "PIG005"
        assert len(state_2.recent_dialogue_turns) == 2

        # Turn 3: User refers using "这头猪"
        prompt_turn_3 = "这头猪最近有没有生病记录？"
        state_3, res_3 = await recovery_engine.recover_and_resolve(sess_id, prompt_turn_3)
        assert res_3.is_anaphora_resolved is True
        assert res_3.active_pig_id == "PIG005"

    @pytest.mark.asyncio
    async def test_entity_switching(self, recovery_engine, session_event_log):
        sess_id = "sess_entity_switch"
        trace_id = "tr_switch"

        # Setup initial state with PIG005
        await session_event_log.append_event(
            sess_id,
            SessionEventType.STATE_ENTITY_EXTRACTED,
            {"entities": {"active_pig_id": "PIG005"}},
            trace_id,
        )

        # Turn: User switches to 8号猪
        prompt_switch = "那8号猪现在多少斤了？"
        state, res = await recovery_engine.recover_and_resolve(sess_id, prompt_switch)

        assert res.switched_entity is True
        assert res.active_pig_id == "PIG008"
        assert state.active_pig_id == "PIG008"

        # Next turn: "它" should now resolve to PIG008
        await session_event_log.append_event(
            sess_id,
            SessionEventType.STATE_ENTITY_EXTRACTED,
            {"entities": {"active_pig_id": "PIG008"}},
            trace_id,
        )
        prompt_follow_up = "它的日增重正常吗？"
        state_next, res_next = await recovery_engine.recover_and_resolve(sess_id, prompt_follow_up)

        assert res_next.is_anaphora_resolved is True
        assert res_next.active_pig_id == "PIG008"

    @pytest.mark.asyncio
    async def test_pen_pronoun_resolution(self, recovery_engine, session_event_log):
        sess_id = "sess_pen_anaphora"
        trace_id = "tr_pen"

        await session_event_log.append_event(
            sess_id,
            SessionEventType.STATE_ENTITY_EXTRACTED,
            {"entities": {"active_pen_id": "PEN_03"}},
            trace_id,
        )

        prompt = "那个舍的氨气浓度和温度是多少？"
        state, res = await recovery_engine.recover_and_resolve(sess_id, prompt)

        assert res.is_anaphora_resolved is True
        assert res.active_pen_id == "PEN_03"
        assert len(res.anaphora_details) >= 1
        assert res.anaphora_details[0]["token"] == "那个舍"
        assert res.anaphora_details[0]["resolved_to"] == "PEN_03"

    @pytest.mark.asyncio
    async def test_pronoun_without_prior_entity_gracefully_unresolved(self, recovery_engine):
        sess_id = "sess_no_prior_entity"
        prompt = "它今天精神好不好？"

        state, res = await recovery_engine.recover_and_resolve(sess_id, prompt)
        assert res.is_anaphora_resolved is False
        assert res.active_pig_id is None
        assert state.active_pig_id is None
