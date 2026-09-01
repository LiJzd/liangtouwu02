# -*- coding: utf-8 -*-
"""
HTTP introspection against the Java backend
===========================================

`HttpIntrospectionDenylist` presents the bearer token to `GET /auth/me` and
reads the verdict off the status code. What matters here is not the happy path
but the mapping of every other outcome:

* 401/403 -> revoked (the authority refuses it)
* 200     -> live, and remembered briefly
* 5xx     -> unknown, so the request must be refused
* network failure -> unknown, likewise refused

The last two are the ones worth pinning down. `except Exception: return False`
would pass a naive test suite while disabling revocation for the length of any
outage.
"""

from __future__ import annotations

import os
import sys

import pytest

_DSH_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _DSH_DIR not in sys.path:
    sys.path.insert(0, _DSH_DIR)

import security.token_denylist as denylist_module  # noqa: E402
from security.token_denylist import (  # noqa: E402
    HttpIntrospectionDenylist,
    TokenDenylistUnavailableError,
)


class _Response:
    def __init__(self, status_code: int):
        self.status_code = status_code


class _HttpxStub:
    """Minimal stand-in for the httpx module surface used by the implementation."""

    def __init__(self, *responses, error=None):
        self._responses = list(responses)
        self._error = error
        self.calls = []

    def get(self, url, headers=None, timeout=None):
        self.calls.append({"url": url, "headers": headers or {}, "timeout": timeout})
        if self._error is not None:
            raise self._error
        if not self._responses:
            raise AssertionError("introspection called more times than scripted")
        nxt = self._responses.pop(0)
        # Keep the last scripted response available for repeat calls.
        if not self._responses:
            self._responses.append(nxt)
        return nxt


@pytest.fixture
def install_httpx(monkeypatch):
    """Inject a stub in place of the lazily imported httpx module."""

    def _install(stub):
        monkeypatch.setitem(sys.modules, "httpx", stub)
        return stub

    return _install


# ---------------------------------------------------------------------------
# Verdict mapping
# ---------------------------------------------------------------------------


def test_http_200_means_not_revoked(install_httpx):
    install_httpx(_HttpxStub(_Response(200)))
    denylist = HttpIntrospectionDenylist("http://backend:8080/api")
    assert denylist.is_revoked("jti_a", "raw.token.value") is False


def test_http_401_means_revoked(install_httpx):
    install_httpx(_HttpxStub(_Response(401)))
    denylist = HttpIntrospectionDenylist("http://backend:8080/api")
    assert denylist.is_revoked("jti_a", "raw.token.value") is True


def test_http_403_means_revoked(install_httpx):
    install_httpx(_HttpxStub(_Response(403)))
    denylist = HttpIntrospectionDenylist("http://backend:8080/api")
    assert denylist.is_revoked("jti_a", "raw.token.value") is True


def test_http_500_is_unknown_and_refuses(install_httpx):
    install_httpx(_HttpxStub(_Response(500)))
    denylist = HttpIntrospectionDenylist("http://backend:8080/api")
    with pytest.raises(TokenDenylistUnavailableError):
        denylist.is_revoked("jti_a", "raw.token.value")


def test_network_failure_is_unknown_and_refuses(install_httpx):
    install_httpx(_HttpxStub(error=OSError("connection refused")))
    denylist = HttpIntrospectionDenylist("http://backend:8080/api")
    with pytest.raises(TokenDenylistUnavailableError) as excinfo:
        denylist.is_revoked("jti_a", "raw.token.value")
    assert "introspection" in str(excinfo.value).lower()


def test_missing_raw_token_refuses_instead_of_assuming_valid(install_httpx):
    stub = install_httpx(_HttpxStub(_Response(200)))
    denylist = HttpIntrospectionDenylist("http://backend:8080/api")

    with pytest.raises(TokenDenylistUnavailableError):
        denylist.is_revoked("jti_a", None)
    assert stub.calls == [], "no request should be attempted without a token"


# ---------------------------------------------------------------------------
# Request shape
# ---------------------------------------------------------------------------


def test_presents_the_token_as_a_bearer_credential(install_httpx):
    stub = install_httpx(_HttpxStub(_Response(200)))
    denylist = HttpIntrospectionDenylist("http://backend:8080/api")

    denylist.is_revoked("jti_a", "raw.token.value")

    call = stub.calls[0]
    assert call["url"] == "http://backend:8080/api/auth/me"
    assert call["headers"]["Authorization"] == "Bearer raw.token.value"


def test_trailing_slash_in_base_url_does_not_double_up(install_httpx):
    stub = install_httpx(_HttpxStub(_Response(200)))
    denylist = HttpIntrospectionDenylist("http://backend:8080/api/")

    denylist.is_revoked("jti_a", "raw.token.value")

    assert stub.calls[0]["url"] == "http://backend:8080/api/auth/me"


def test_request_carries_a_timeout(install_httpx):
    stub = install_httpx(_HttpxStub(_Response(200)))
    denylist = HttpIntrospectionDenylist("http://backend:8080/api", timeout_seconds=1.5)

    denylist.is_revoked("jti_a", "raw.token.value")

    # No timeout means a hung backend hangs every authenticated request here.
    assert stub.calls[0]["timeout"] == 1.5


# ---------------------------------------------------------------------------
# Caching
# ---------------------------------------------------------------------------


def test_accepted_token_is_cached_for_the_ttl(install_httpx):
    stub = install_httpx(_HttpxStub(_Response(200)))
    denylist = HttpIntrospectionDenylist("http://backend:8080/api", cache_ttl_seconds=60)

    for _ in range(5):
        assert denylist.is_revoked("jti_a", "raw.token.value") is False

    assert len(stub.calls) == 1, (
        "each call introspected again; a single chat turn would hit the backend "
        "once per tool invocation"
    )


def test_cache_expiry_triggers_a_fresh_check(install_httpx, monkeypatch):
    stub = install_httpx(_HttpxStub(_Response(200)))
    denylist = HttpIntrospectionDenylist("http://backend:8080/api", cache_ttl_seconds=30)

    clock = {"now": 1000.0}
    monkeypatch.setattr(denylist_module.time, "monotonic", lambda: clock["now"])

    assert denylist.is_revoked("jti_a", "raw.token.value") is False
    clock["now"] += 31.0
    assert denylist.is_revoked("jti_a", "raw.token.value") is False

    assert len(stub.calls) == 2, "revocation would never propagate after the first check"


def test_refusals_are_not_cached(install_httpx):
    """A 401 must not be remembered; the next request re-asks."""
    stub = install_httpx(_HttpxStub(_Response(401), _Response(200)))
    denylist = HttpIntrospectionDenylist("http://backend:8080/api", cache_ttl_seconds=60)

    assert denylist.is_revoked("jti_a", "raw.token.value") is True
    # A transient refusal should not lock the token out for the whole TTL.
    assert denylist.is_revoked("jti_a", "raw.token.value") is False
    assert len(stub.calls) == 2


def test_revocation_takes_effect_after_cached_entry_is_dropped(install_httpx, monkeypatch):
    stub = install_httpx(_HttpxStub(_Response(200)))
    denylist = HttpIntrospectionDenylist("http://backend:8080/api", cache_ttl_seconds=30)

    clock = {"now": 500.0}
    monkeypatch.setattr(denylist_module.time, "monotonic", lambda: clock["now"])

    assert denylist.is_revoked("jti_a", "raw.token.value") is False

    # Backend now refuses it (user logged out).
    stub._responses = [_Response(401)]
    clock["now"] += 31.0

    assert denylist.is_revoked("jti_a", "raw.token.value") is True


def test_zero_ttl_disables_caching(install_httpx):
    stub = install_httpx(_HttpxStub(_Response(200)))
    denylist = HttpIntrospectionDenylist("http://backend:8080/api", cache_ttl_seconds=0)

    denylist.is_revoked("jti_a", "raw.token.value")
    denylist.is_revoked("jti_a", "raw.token.value")

    assert len(stub.calls) == 2


def test_cache_is_keyed_per_token(install_httpx):
    stub = install_httpx(_HttpxStub(_Response(200)))
    denylist = HttpIntrospectionDenylist("http://backend:8080/api", cache_ttl_seconds=60)

    denylist.is_revoked("jti_a", "token.a")
    denylist.is_revoked("jti_b", "token.b")

    assert len(stub.calls) == 2, "one token's result was reused for another"


def test_cache_does_not_grow_without_bound(install_httpx, monkeypatch):
    install_httpx(_HttpxStub(_Response(200)))
    denylist = HttpIntrospectionDenylist("http://backend:8080/api", cache_ttl_seconds=30)

    clock = {"now": 0.0}
    monkeypatch.setattr(denylist_module.time, "monotonic", lambda: clock["now"])

    for i in range(5000):
        clock["now"] += 1.0
        denylist.is_revoked(f"jti_{i}", f"token_{i}")

    # Entries past their deadline are dropped when the map is pruned; a
    # long-lived process must not retain one per token it has ever seen.
    assert len(denylist._accepted) < 4096
