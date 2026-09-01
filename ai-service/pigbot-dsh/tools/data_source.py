# -*- coding: utf-8 -*-
"""
PigBot DSH - Data provenance and the demo-data switch
=====================================================

The demo build shared one shape across most read tools::

    try:
        ... call the real backend ...
    except Exception as e:
        logger.debug(...)          # invisible
    return <hand-written plausible numbers>

Every failure therefore became a confident answer. A farmer asking about a pig
whose record could not be loaded was told its temperature was 38.6°C and its
condition normal, which is exactly the sort of answer that gets acted on.

Two rules replace it:

1. **Live is the default.** If the source of truth cannot answer, the tool
   raises `DataUnavailableError`. "I could not read this" is a useful answer;
   an invented temperature is not.
2. **Demo data is opt-in and labelled.** `PIGBOT_DATA_MODE=demo` re-enables the
   canned profiles for presentations, but each payload carries
   `data_source="demo_fixture"` so the UI, the logs and the model can all tell
   it apart from a real reading. It is refused outright in production.
"""

from __future__ import annotations

import logging
import os

logger = logging.getLogger("pigbot_dsh.data_source")

DATA_MODE_LIVE = "live"
DATA_MODE_DEMO = "demo"

#: Value placed in a payload's `data_source` field.
SOURCE_LIVE = "live_backend"
SOURCE_DEMO = "demo_fixture"


class DataUnavailableError(RuntimeError):
    """
    Raised when a tool cannot obtain real data.

    Deliberately an exception rather than a partial payload: the registry turns
    it into `success=False`, so the agent reports the gap instead of narrating
    invented numbers, and the tool's circuit breaker sees the failure.
    """

    def __init__(self, resource: str, reason: str = "", hint: str = ""):
        self.resource = resource
        self.reason = reason
        message = f"No data available for {resource}"
        if reason:
            message += f": {reason}"
        if hint:
            message += f". {hint}"
        super().__init__(message)


def is_production() -> bool:
    return (os.getenv("PIGBOT_ENV") or "development").strip().lower() in {
        "prod",
        "production",
    }


def get_data_mode() -> str:
    """
    Resolve the active data mode.

    `demo` is refused in production so a stray environment variable cannot turn a
    live farm's dashboard into fiction.
    """
    mode = (os.getenv("PIGBOT_DATA_MODE") or DATA_MODE_LIVE).strip().lower()
    if mode not in {DATA_MODE_LIVE, DATA_MODE_DEMO}:
        raise ValueError(
            f"PIGBOT_DATA_MODE must be '{DATA_MODE_LIVE}' or '{DATA_MODE_DEMO}', got '{mode}'"
        )
    if mode == DATA_MODE_DEMO and is_production():
        raise ValueError(
            "PIGBOT_DATA_MODE=demo is forbidden when PIGBOT_ENV=production: "
            "operators would be shown fabricated livestock data"
        )
    return mode


def demo_data_allowed() -> bool:
    """True when canned fixtures may be served in place of real data."""
    return get_data_mode() == DATA_MODE_DEMO
