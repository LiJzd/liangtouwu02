# -*- coding: utf-8 -*-
"""
The `ses` (session start) claim
===============================

Java's `POST /auth/refresh` slides a token's expiry forward. Left at that, a
session could be extended forever and a stolen token would be a permanent
credential, so renewal is also capped by an absolute limit measured from the
*first* login. `ses` is what that limit is measured against.

Both stacks share one claim contract, so this side has to emit and read the
claim too -- otherwise a token minted here would be refused for renewal there,
and the drift would only show up in production.

The property that matters: `ses` is pinned to the first login while `iat` moves
forward on renewal. Making `ses` track `iat` is the natural mistake, and it
disables the cap while leaving every visible behaviour intact.
"""

from __future__ import annotations

import os
import sys
import time

import jwt
import pytest

_DSH_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _DSH_DIR not in sys.path:
    sys.path.insert(0, _DSH_DIR)

from security.auth import mint_token, verify_token  # noqa: E402
from security.token_denylist import reset_token_denylist  # noqa: E402

TEST_SECRET = "pigbot_session_claim_test_signing_secret_v1"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("PIGBOT_JWT_SECRET", TEST_SECRET)
    monkeypatch.setenv("PIGBOT_AUTH_MODE", "jwt")
    monkeypatch.delenv("PIGBOT_JWT_ISSUER", raising=False)
    monkeypatch.delenv("PIGBOT_JWT_AUDIENCE", raising=False)
    # `PIGBOT_JAVA_API_BASE_URL` is unset here, so the denylist resolves to the
    # offline NullTokenDenylist. Dropping any instance another test module cached
    # keeps that true regardless of execution order -- an introspecting instance
    # left behind would turn the last test in this file into a network call.
    monkeypatch.delenv("PIGBOT_JAVA_API_BASE_URL", raising=False)
    reset_token_denylist()
    yield
    reset_token_denylist()


def _claims(token: str) -> dict:
    return jwt.decode(token, TEST_SECRET, algorithms=["HS256"])


# ---------------------------------------------------------------------------
# Minting
# ---------------------------------------------------------------------------


def test_minted_token_carries_ses():
    claims = _claims(mint_token(user_id="farmer_01", tenant_id="tenant_alpha"))
    assert "ses" in claims, "Java refuses to renew a token with no session start"


def test_ses_defaults_to_now_for_a_fresh_login():
    before = int(time.time())
    claims = _claims(mint_token(user_id="farmer_01", tenant_id="tenant_alpha"))
    assert before <= claims["ses"] <= int(time.time()) + 1


def test_explicit_session_start_is_honoured():
    origin = int(time.time()) - 7200
    claims = _claims(
        mint_token(user_id="farmer_01", tenant_id="tenant_alpha", session_started_at=origin)
    )
    assert claims["ses"] == origin


def test_ses_is_independent_of_iat():
    """A renewed token has a fresh `iat` but the original `ses`."""
    origin = int(time.time()) - 10800
    claims = _claims(
        mint_token(user_id="farmer_01", tenant_id="tenant_alpha", session_started_at=origin)
    )
    assert claims["ses"] == origin
    assert claims["iat"] > claims["ses"], (
        "ses tracked iat; the absolute session cap can then never be reached and "
        "a token can be renewed indefinitely"
    )


def test_ses_is_an_integer_so_java_can_read_it_as_a_number():
    claims = _claims(mint_token(user_id="farmer_01", tenant_id="tenant_alpha"))
    assert isinstance(claims["ses"], int)


# ---------------------------------------------------------------------------
# Verifying
# ---------------------------------------------------------------------------


def test_verify_projects_session_start():
    origin = int(time.time()) - 3600
    identity = verify_token(
        mint_token(user_id="farmer_01", tenant_id="tenant_alpha", session_started_at=origin)
    )
    assert identity.session_started_at == float(origin)


def test_verify_falls_back_to_iat_when_ses_absent():
    """Tokens predating the claim must keep working, not log everyone out."""
    now = int(time.time())
    legacy = jwt.encode(
        {
            "sub": "farmer_01",
            "tid": "tenant_alpha",
            "role": "FARMER",
            "iat": now - 600,
            "exp": now + 600,
        },
        TEST_SECRET,
        algorithm="HS256",
    )

    identity = verify_token(legacy)
    assert identity.session_started_at == float(now - 600)


def test_verify_tolerates_a_malformed_ses():
    now = int(time.time())
    broken = jwt.encode(
        {
            "sub": "farmer_01",
            "tid": "tenant_alpha",
            "role": "FARMER",
            "ses": "not-a-timestamp",
            "iat": now - 300,
            "exp": now + 600,
        },
        TEST_SECRET,
        algorithm="HS256",
    )

    # Falls back to iat rather than rejecting: a junk claim is an issuer defect,
    # not grounds to refuse an otherwise valid signature.
    identity = verify_token(broken)
    assert identity.session_started_at == float(now - 300)


def test_session_start_survives_channel_refinement():
    """The X-Channel path rebuilds the identity; it must not drop the claim."""
    import security.auth as auth_module

    origin = int(time.time()) - 1800
    token = mint_token(
        user_id="farmer_01", tenant_id="tenant_alpha", channel="web",
        session_started_at=origin,
    )

    identity = auth_module.authenticate_headers(
        {"Authorization": f"Bearer {token}", "X-Channel": "qq"}
    )

    assert identity.channel == "qq"
    # Dropping it here would quietly disable the session cap for any request
    # that carries an X-Channel header.
    assert identity.session_started_at == float(origin)
