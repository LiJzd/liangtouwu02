# -*- coding: utf-8 -*-
"""
PigBot DSH - Session State Recovery Engine & Anaphora Resolver
=============================================================
Reconstructs session state from immutable event logs, tracks active entities
(active_pig_id, active_pen_id, active_camera_id), and resolves multi-turn
pronouns and anaphoric references ("它", "这头猪", "那个舍", etc.).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

try:
    from .event_log import (
        SessionEvent,
        SessionEventLog,
        SessionEventType,
        global_session_event_log,
    )
except (ImportError, ValueError):
    from session.event_log import (
        SessionEvent,
        SessionEventLog,
        SessionEventType,
        global_session_event_log,
    )

logger = logging.getLogger("pigbot_dsh.session.state_recovery")

# Chinese numerals map
_CN_NUM_MAP = {
    "零": 0, "〇": 0, "0": 0,
    "一": 1, "1": 1, "壹": 1,
    "二": 2, "两": 2, "2": 2, "贰": 2,
    "三": 3, "3": 3, "叁": 3,
    "四": 4, "4": 4, "肆": 4,
    "五": 5, "5": 5, "伍": 5,
    "六": 6, "6": 6, "陆": 6,
    "七": 7, "7": 7, "柒": 7,
    "八": 8, "8": 8, "捌": 8,
    "九": 9, "9": 9, "玖": 9,
    "十": 10, "10": 10, "拾": 10,
}


def _parse_chinese_or_arabic_int(num_str: str) -> Optional[int]:
    """Parse integer from Arabic or basic Chinese numerals (e.g. '5', '五', '十', '十二')."""
    num_str = num_str.strip()
    if not num_str:
        return None
    if num_str.isdigit():
        return int(num_str)
    
    # Simple Chinese number parser for 1-99
    if num_str in _CN_NUM_MAP:
        return _CN_NUM_MAP[num_str]
    
    if len(num_str) == 2 and num_str.startswith("十"):
        unit = _CN_NUM_MAP.get(num_str[1])
        if unit is not None:
            return 10 + unit
    elif len(num_str) == 2 and num_str.endswith("十"):
        tens = _CN_NUM_MAP.get(num_str[0])
        if tens is not None:
            return tens * 10
    elif len(num_str) == 3 and num_str[1] == "十":
        tens = _CN_NUM_MAP.get(num_str[0])
        unit = _CN_NUM_MAP.get(num_str[2])
        if tens is not None and unit is not None:
            return tens * 10 + unit
            
    return None


def standardize_pig_id(raw_id: str) -> str:
    """
    Standardize pig identifier into canonical format:
    - e.g. '5' -> 'PIG005'
    - e.g. '5号猪' -> 'PIG005'
    - e.g. '五号猪' -> 'PIG005'
    - e.g. 'PIG001' -> 'PIG001'
    - e.g. 'pig002' -> 'PIG002'
    - e.g. 'LTW-003' -> 'LTW-003'
    """
    raw_id = raw_id.strip()
    if not raw_id:
        return ""

    if raw_id.isdigit():
        num = int(raw_id)
        return f"PIG{num:03d}"

    if raw_id in _CN_NUM_MAP:
        num = _CN_NUM_MAP[raw_id]
        return f"PIG{num:03d}"

    # Check if raw_id is like '5号猪' or '五号猪' or '5号'
    m_cn = re.match(r"^([0-9]+|[一二两三四五六七八九十]+)(?:号猪?|号)?$", raw_id)
    if m_cn:
        num = _parse_chinese_or_arabic_int(m_cn.group(1))
        if num is not None:
            return f"PIG{num:03d}"

    # Check if standard uppercase format
    if raw_id.upper().startswith("PIG") and raw_id[3:].isdigit():
        num = int(raw_id[3:])
        return f"PIG{num:03d}"

    return raw_id.upper()


def standardize_pen_id(raw_id: str) -> str:
    """
    Standardize pen/barn identifier into canonical format:
    - e.g. '3' -> 'PEN_03'
    - e.g. '3号舍' -> 'PEN_03'
    - e.g. '01 扇区' -> 'PEN_01'
    - e.g. 'PEN_03' -> 'PEN_03'
    """
    raw_id = raw_id.strip()
    if not raw_id:
        return ""

    if raw_id.isdigit():
        num = int(raw_id)
        return f"PEN_{num:02d}"

    if raw_id in _CN_NUM_MAP:
        num = _CN_NUM_MAP[raw_id]
        return f"PEN_{num:02d}"

    m_cn = re.match(r"^([0-9]+|[一二两三四五六七八九十]+)号?(?:舍|栏|圈|扇区|栋)?$", raw_id)
    if m_cn:
        num = _parse_chinese_or_arabic_int(m_cn.group(1))
        if num is not None:
            return f"PEN_{num:02d}"

    m_sec = re.match(r"^([0-9]{1,2})\s*扇区", raw_id)
    if m_sec:
        num = int(m_sec.group(1))
        return f"PEN_{num:02d}"

    return raw_id.upper()


# Regex patterns for explicit entity extraction
_PIG_EXPLICIT_PATTERNS = [
    re.compile(r"\b(PIG[0-9]{3,6})\b", re.IGNORECASE),
    re.compile(r"\b(LTW-[0-9]{3,6})\b", re.IGNORECASE),
    re.compile(r"\b(JIN-HUA-PIG-[0-9]{2,6})\b", re.IGNORECASE),
    re.compile(r"(?:耳标(?:号)?|猪只编号|编号|ID)[:：\s]*([A-Za-z0-9_-]{3,20})", re.IGNORECASE),
    re.compile(r"([0-9]+|[一二两三四五六七八九十]+)号猪"),
    re.compile(r"猪只\s*([0-9]+|[一二两三四五六七八九十]+)"),
    re.compile(r"第\s*([0-9]+|[一二两三四五六七八九十]+)\s*头猪"),
]

_PEN_EXPLICIT_PATTERNS = [
    re.compile(r"\b(PEN[_-]?[0-9A-Za-z]+)\b", re.IGNORECASE),
    re.compile(r"\b(BARN[_-]?[0-9A-Za-z]+)\b", re.IGNORECASE),
    re.compile(r"([0-9]+|[一二两三四五六七八九十]+)号(?:舍|栏|圈|扇区|栋|棚)"),
    re.compile(r"([0-9]{1,2})\s*扇区"),
]

_CAMERA_EXPLICIT_PATTERNS = [
    re.compile(r"\b(CAM[_-]?[0-9A-Za-z]+)\b", re.IGNORECASE),
    re.compile(r"([0-9]+|[一二两三四五六七八九十]+)号摄像头"),
    re.compile(r"摄像头\s*([0-9A-Za-z_-]+)"),
]

# Anaphora / Pronoun triggers for pigs
_PIG_PRONOUN_PATTERNS = [
    re.compile(r"(?:^|[\s，。！？,!?])(它(?:的)?)(?:[\s，。！？,!?]|长势|体重|生病|发烧|吃食|疫苗|怎么|如何|好不好|未来|今天|现在|情况|体况|体温|采食|日增重|$)", re.IGNORECASE),
    re.compile(r"(这头猪|这只猪|这头|这只|该猪|此猪|该头猪|这头小猪|这头肉猪|那头猪|那只猪|那头|那只|那头小猪)"),
]

# Anaphora / Pronoun triggers for pens
_PEN_PRONOUN_PATTERNS = [
    re.compile(r"(那个舍|这间舍|这个舍|该舍|此舍|本舍|那个栋|这间栋|这个栋|该栋|那间舍|那间栏|这间栏|这个栏|该栏)"),
]


@dataclass
class SessionState:
    """
    Reconstructed state of an active conversation session.
    """
    session_id: str
    tenant_id: str = "default_tenant"
    user_id: str = "anonymous_user"
    active_pig_id: Optional[str] = None
    active_pen_id: Optional[str] = None
    active_camera_id: Optional[str] = None
    pending_approval_ticket: Optional[Dict[str, Any]] = None
    recent_dialogue_turns: List[Dict[str, str]] = field(default_factory=list)
    state_variables: Dict[str, Any] = field(default_factory=dict)
    last_tool_invoked: Optional[str] = None
    last_tool_result: Optional[Dict[str, Any]] = None
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> Dict[str, Any]:
        """Convert state to serializable dictionary."""
        return {
            "session_id": self.session_id,
            "tenant_id": self.tenant_id,
            "user_id": self.user_id,
            "active_pig_id": self.active_pig_id,
            "active_pen_id": self.active_pen_id,
            "active_camera_id": self.active_camera_id,
            "pending_approval_ticket": self.pending_approval_ticket,
            "recent_dialogue_turns": self.recent_dialogue_turns,
            "state_variables": self.state_variables,
            "last_tool_invoked": self.last_tool_invoked,
            "last_tool_result": self.last_tool_result,
            "updated_at": self.updated_at,
        }


@dataclass
class EntityResolutionResult:
    """
    Result of entity extraction and pronoun resolution.
    """
    original_prompt: str
    resolved_prompt: str
    active_pig_id: Optional[str] = None
    active_pen_id: Optional[str] = None
    active_camera_id: Optional[str] = None
    is_anaphora_resolved: bool = False
    anaphora_details: List[Dict[str, Any]] = field(default_factory=list)
    switched_entity: bool = False
    extracted_entities: Dict[str, Any] = field(default_factory=dict)


class SessionStateRecoveryEngine:
    """
    Reconstructs session state from immutable event logs and resolves entity anaphora.
    """

    def __init__(self, event_log: Optional[SessionEventLog] = None):
        self.event_log = event_log or global_session_event_log

    async def reconstruct_state(
        self,
        session_id: str,
        default_tenant: str = "default_tenant",
        default_user: str = "anonymous_user",
    ) -> SessionState:
        """
        Reconstruct the up-to-date state of a session by replaying its historical event log.
        """
        events = await self.event_log.get_events(session_id)
        state = SessionState(
            session_id=session_id,
            tenant_id=default_tenant,
            user_id=default_user,
        )

        for event in events:
            etype = event.event_type
            payload = event.payload or {}

            if etype == SessionEventType.SESSION_START.value:
                state.tenant_id = payload.get("tenant_id", state.tenant_id)
                state.user_id = payload.get("user_id", state.user_id)
                if "active_pig_id" in payload and payload["active_pig_id"]:
                    state.active_pig_id = standardize_pig_id(payload["active_pig_id"])
                if "active_pen_id" in payload and payload["active_pen_id"]:
                    state.active_pen_id = standardize_pen_id(payload["active_pen_id"])

            elif etype == SessionEventType.STATE_ENTITY_EXTRACTED.value:
                entities = payload.get("entities", {})
                if entities.get("active_pig_id"):
                    state.active_pig_id = standardize_pig_id(entities["active_pig_id"])
                if entities.get("active_pen_id"):
                    state.active_pen_id = standardize_pen_id(entities["active_pen_id"])
                if entities.get("active_camera_id"):
                    state.active_camera_id = entities["active_camera_id"]
                if "variables" in payload:
                    state.state_variables.update(payload["variables"])

            elif etype == SessionEventType.USER_INPUT.value:
                text = payload.get("text", "")
                if text:
                    state.recent_dialogue_turns.append({"role": "user", "content": text})

            elif etype == SessionEventType.AGENT_FINAL_ANSWER.value:
                reply = payload.get("reply", "") or payload.get("content", "")
                if reply:
                    state.recent_dialogue_turns.append({"role": "assistant", "content": reply})

            elif etype == SessionEventType.TOOL_INVOKED.value:
                state.last_tool_invoked = payload.get("tool_name")
                args = payload.get("args", {})
                if args.get("pig_id"):
                    state.active_pig_id = standardize_pig_id(args["pig_id"])
                if args.get("area"):
                    pen = standardize_pen_id(args["area"])
                    if pen:
                        state.active_pen_id = pen

            elif etype == SessionEventType.TOOL_RESULT_OBSERVED.value:
                state.last_tool_result = payload.get("raw_data") or payload.get("data")

            elif etype == SessionEventType.APPROVAL_SUSPENDED.value:
                state.pending_approval_ticket = payload.get("ticket") or payload

            elif etype in (
                SessionEventType.APPROVAL_RESOLVED.value,
                SessionEventType.APPROVAL_EXPIRED.value,
            ):
                state.pending_approval_ticket = None

        # Keep max 20 dialogue turns to avoid unbounded context window
        if len(state.recent_dialogue_turns) > 20:
            state.recent_dialogue_turns = state.recent_dialogue_turns[-20:]

        state.updated_at = datetime.now(timezone.utc).isoformat()
        return state

    def resolve_entities_and_anaphora(
        self,
        prompt: str,
        current_state: SessionState,
    ) -> EntityResolutionResult:
        """
        Analyze prompt text, extract new explicit entities, or resolve pronouns
        ('它', '这头猪', '那个舍') against current session state.
        """
        extracted_pig: Optional[str] = None
        extracted_pen: Optional[str] = None
        extracted_cam: Optional[str] = None
        anaphora_details: List[Dict[str, Any]] = []
        is_anaphora_resolved = False
        switched_entity = False

        # 1. Check for explicit Pig ID in prompt
        for pattern in _PIG_EXPLICIT_PATTERNS:
            m = pattern.search(prompt)
            if m:
                raw_pig = m.group(1) if m.groups() else m.group(0)
                extracted_pig = standardize_pig_id(raw_pig)
                break

        # 2. Check for explicit Pen/Barn in prompt
        for pattern in _PEN_EXPLICIT_PATTERNS:
            m = pattern.search(prompt)
            if m:
                raw_pen = m.group(1) if m.groups() else m.group(0)
                extracted_pen = standardize_pen_id(raw_pen)
                break

        # 3. Check for explicit Camera in prompt
        for pattern in _CAMERA_EXPLICIT_PATTERNS:
            m = pattern.search(prompt)
            if m:
                raw_cam = m.group(1) if m.groups() else m.group(0)
                extracted_cam = raw_cam.upper()
                break

        # 4. Handle Pig Entity State & Anaphora
        final_pig_id = current_state.active_pig_id
        resolved_prompt = prompt

        if extracted_pig:
            # Explicit new pig mentioned
            if current_state.active_pig_id and current_state.active_pig_id != extracted_pig:
                switched_entity = True
                logger.info(
                    f"Entity switch detected: Pig '{current_state.active_pig_id}' -> '{extracted_pig}'"
                )
            final_pig_id = extracted_pig
        else:
            # Check for Pig Pronoun / Anaphora
            has_pig_pronoun = False
            matched_token = ""
            for pattern in _PIG_PRONOUN_PATTERNS:
                m = pattern.search(prompt)
                if m:
                    has_pig_pronoun = True
                    matched_token = m.group(1)
                    break

            if has_pig_pronoun:
                if current_state.active_pig_id:
                    final_pig_id = current_state.active_pig_id
                    is_anaphora_resolved = True
                    anaphora_details.append({
                        "type": "pig",
                        "token": matched_token,
                        "resolved_to": current_state.active_pig_id,
                    })
                    logger.info(
                        f"Resolved pronoun '{matched_token}' to active_pig_id '{current_state.active_pig_id}'"
                    )
                else:
                    logger.warning(
                        f"Pronoun '{matched_token}' found but active_pig_id is None in session state."
                    )

        # 5. Handle Pen Entity State & Anaphora
        final_pen_id = current_state.active_pen_id
        if extracted_pen:
            if current_state.active_pen_id and current_state.active_pen_id != extracted_pen:
                switched_entity = True
                logger.info(
                    f"Entity switch detected: Pen '{current_state.active_pen_id}' -> '{extracted_pen}'"
                )
            final_pen_id = extracted_pen
        else:
            # Check for Pen Pronoun
            has_pen_pronoun = False
            matched_pen_token = ""
            for pattern in _PEN_PRONOUN_PATTERNS:
                m = pattern.search(prompt)
                if m:
                    has_pen_pronoun = True
                    matched_pen_token = m.group(1)
                    break

            if has_pen_pronoun:
                if current_state.active_pen_id:
                    final_pen_id = current_state.active_pen_id
                    is_anaphora_resolved = True
                    anaphora_details.append({
                        "type": "pen",
                        "token": matched_pen_token,
                        "resolved_to": current_state.active_pen_id,
                    })
                    logger.info(
                        f"Resolved pen pronoun '{matched_pen_token}' to active_pen_id '{current_state.active_pen_id}'"
                    )

        # 6. Handle Camera
        final_cam_id = extracted_cam or current_state.active_camera_id

        extracted_entities = {
            "active_pig_id": final_pig_id,
            "active_pen_id": final_pen_id,
            "active_camera_id": final_cam_id,
        }

        return EntityResolutionResult(
            original_prompt=prompt,
            resolved_prompt=resolved_prompt,
            active_pig_id=final_pig_id,
            active_pen_id=final_pen_id,
            active_camera_id=final_cam_id,
            is_anaphora_resolved=is_anaphora_resolved,
            anaphora_details=anaphora_details,
            switched_entity=switched_entity,
            extracted_entities=extracted_entities,
        )

    async def recover_and_resolve(
        self,
        session_id: str,
        prompt: str,
        default_tenant: str = "default_tenant",
        default_user: str = "anonymous_user",
    ) -> Tuple[SessionState, EntityResolutionResult]:
        """
        One-stop async pipeline: Reconstructs state from logs, resolves anaphora in prompt,
        updates state with newly resolved entities, and returns (state, resolution_result).
        """
        state = await self.reconstruct_state(
            session_id=session_id,
            default_tenant=default_tenant,
            default_user=default_user,
        )

        res = self.resolve_entities_and_anaphora(prompt, state)

        # Update state entities
        if res.active_pig_id:
            state.active_pig_id = res.active_pig_id
        if res.active_pen_id:
            state.active_pen_id = res.active_pen_id
        if res.active_camera_id:
            state.active_camera_id = res.active_camera_id

        return state, res


# Global default instance
global_state_recovery_engine = SessionStateRecoveryEngine()
