# -*- coding: utf-8 -*-
"""
Token revocation on the AI service
==================================

The browser reaches this service directly: the dev proxy routes `/api/v1/**`
here and only `/api/**` to Java. So `POST /auth/logout` on the Java side used
to leave the assistant endpoints still accepting the revoked token until it
expired -- logout worked everywhere except the chat window.

These tests cover the check itself, and above all its *failure direction*:
when the backend cannot be reached, the request must be refused rather than
waved through.
"""

from __future__ import annotations

import os
import sys

import pytest

_DSH_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _DSH_DIR not in sys.path:
    sys.path.insert(0, _DSH_DIR)

from security.auth import (  # noqa: E402
    AuthConfigurationError,
    AuthenticationError,
    mint_token,
)
from security.token_denylist import (  # noqa: E402
    HttpIntrospectionDenylist,
    NullTokenDenylist,
    TokenDenylistUnavailableError,
    get_token_denylist,
    reset_token_denylist,
    set_token_denylist,
)
import security.auth as auth_module  # noqa: E402

TEST_SECRET = "pigbot_revocation_test_signing_secret_key_v1"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    """Each test starts from a known, offline configuration."""
    monkeypatch.setenv("PIGBOT_JWT_SECRET", TEST_SECRET)
    monkeypatch.setenv("PIGBOT_AUTH_MODE", "jwt")
    monkeypatch.delenv("PIGBOT_JWT_ISSUER", raising=False)
    monkeypatch.delenv("PIGBOT_JWT_AUDIENCE", raising=False)
    monkeypatch.delenv("PIGBOT_JAVA_API_BASE_URL", raising=False)
    monkeypatch.delenv("JAVA_API_BASE_URL", raising=False)
    monkeypatch.delenv("PIGBOT_TOKEN_REVOCATION_CHECK", raising=False)
    monkeypatch.delenv("PIGBOT_ENV", raising=False)
    reset_token_denylist()
    yield
    reset_token_denylist()


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _token(user_id: str = "farmer_01", tenant_id: str = "tenant_alpha") -> str:
    return mint_token(user_id=user_id, tenant_id=tenant_id, role="FARMER")


class _StubDenylist:
    """Records calls and returns a scripted answer."""

    def __init__(self, revoked=False, raises=None):
        self.revoked = revoked
        self.raises = raises
        self.calls = []

    def is_revoked(self, jti, token=None):
        self.calls.append((jti, token))
        if self.raises is not None:
            raise self.raises
        return self.revoked


# ---------------------------------------------------------------------------
# Wiring into authenticate_headers
# ---------------------------------------------------------------------------


def test_valid_token_passes_when_not_revoked():
    set_token_denylist(_StubDenylist(revoked=False))
    identity = auth_module.authenticate_headers(_headers(_token()))
    assert identity.user_id == "farmer_01"
    assert identity.tenant_id == "tenant_alpha"


def test_revoked_token_is_refused():
    set_token_denylist(_StubDenylist(revoked=True))
    with pytest.raises(AuthenticationError) as excinfo:
        auth_module.authenticate_headers(_headers(_token()))
    assert excinfo.value.reason == "revoked"


def test_revocation_check_receives_jti_and_raw_token():
    stub = _StubDenylist(revoked=False)
    set_token_denylist(stub)
    raw = _token()

    auth_module.authenticate_headers(_headers(raw))

    assert len(stub.calls) == 1
    jti, token = stub.calls[0]
    # Without the raw token the introspecting implementation has nothing to
    # present to the backend.
    assert token == raw
    assert jti and isinstance(jti, str)


def test_unavailable_denylist_refuses_rather_than_allowing():
    set_token_denylist(
        _StubDenylist(raises=TokenDenylistUnavailableError("backend unreachable"))
    )
    with pytest.raises(AuthenticationError) as excinfo:
        auth_module.authenticate_headers(_headers(_token()))
    # The distinct reason lets the caller tell "your credential is bad" from
    # "we could not check" -- the second is retryable.
    assert excinfo.value.reason == "denylist_unavailable"


def test_dev_header_identity_skips_revocation_check(monkeypatch):
    """Self-asserted dev identities have no token, so there is nothing to check."""
    monkeypatch.setenv("PIGBOT_AUTH_MODE", "dev_insecure_headers")
    stub = _StubDenylist(revoked=True)
    set_token_denylist(stub)

    identity = auth_module.authenticate_headers({"X-User-ID": "tenant_x"})

    assert identity.verified is False
    assert stub.calls == [], "dev-mode identity should not consult the denylist"


# ---------------------------------------------------------------------------
# NullTokenDenylist and production gating
# ---------------------------------------------------------------------------


def test_null_denylist_reports_nothing_revoked():
    assert NullTokenDenylist().is_revoked("any_jti", "any_token") is False


def test_defaults_to_null_denylist_when_backend_url_absent():
    assert isinstance(get_token_denylist(), NullTokenDenylist)


def test_production_without_backend_url_refuses_to_start(monkeypatch):
    monkeypatch.setenv("PIGBOT_ENV", "production")
    with pytest.raises(AuthConfigurationError) as excinfo:
        get_token_denylist()
    assert "PIGBOT_JAVA_API_BASE_URL" in str(excinfo.value)


def test_production_cannot_disable_revocation_checking(monkeypatch):
    monkeypatch.setenv("PIGBOT_ENV", "production")
    monkeypatch.setenv("PIGBOT_JAVA_API_BASE_URL", "http://backend:8080/api")
    monkeypatch.setenv("PIGBOT_TOKEN_REVOCATION_CHECK", "false")

    with pytest.raises(AuthConfigurationError) as excinfo:
        get_token_denylist()
    assert "PIGBOT_TOKEN_REVOCATION_CHECK" in str(excinfo.value)


def test_backend_url_selects_introspection_implementation(monkeypatch):
    monkeypatch.setenv("PIGBOT_JAVA_API_BASE_URL", "http://backend:8080/api")
    assert isinstance(get_token_denylist(), HttpIntrospectionDenylist)


def test_disabling_check_is_allowed_outside_production(monkeypatch):
    monkeypatch.setenv("PIGBOT_JAVA_API_BASE_URL", "http://backend:8080/api")
    monkeypatch.setenv("PIGBOT_TOKEN_REVOCATION_CHECK", "false")
    assert isinstance(get_token_denylist(), NullTokenDenylist)
