# -*- coding: utf-8 -*-
"""
Telling "bad credential" apart from "could not check it"
=======================================================

Both refuse the request, so it is tempting to answer 401 for both. That choice
has a cost the status code hides: the frontend interceptor treats 401 as
"session over" -- it deletes the stored token and redirects to the login page.
Apply that to a five-second backend hiccup and every active user is logged out
of a session that was perfectly valid, into a login form that cannot work until
the same backend recovers.

So an infrastructure fault answers 503 with `Retry-After`. The token is still
not honoured while its status is unknown; the difference is only in what the
client is told to do next.
"""

from __future__ import annotations

import os
import sys

_DSH_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _DSH_DIR not in sys.path:
    sys.path.insert(0, _DSH_DIR)

from security.tenant_context import TenantAccessDeniedError  # noqa: E402


def _response_for(error: TenantAccessDeniedError):
    from controller import _auth_failure_response

    return _auth_failure_response(error)


# ---------------------------------------------------------------------------
# The error type carries the distinction
# ---------------------------------------------------------------------------


def test_plain_denial_is_not_retryable():
    assert TenantAccessDeniedError("no token").retryable is False


def test_missing_reason_is_not_retryable():
    # Existing call sites raise without a reason; they must keep meaning 401.
    assert TenantAccessDeniedError("legacy call site").retryable is False


def test_denylist_unavailable_is_retryable():
    assert TenantAccessDeniedError("unknown", reason="denylist_unavailable").retryable is True


def test_bad_signature_is_not_retryable():
    assert TenantAccessDeniedError("forged", reason="invalid_signature").retryable is False


def test_expired_token_is_not_retryable():
    # An expired token genuinely needs a new login, so 401 is correct here.
    assert TenantAccessDeniedError("expired", reason="expired").retryable is False


# ---------------------------------------------------------------------------
# Mapping to a response
# ---------------------------------------------------------------------------


def test_bad_credential_answers_401():
    response = _response_for(TenantAccessDeniedError("invalid token", reason="invalid_token"))
    assert response.status_code == 401


def test_unknown_status_answers_503_not_401():
    response = _response_for(
        TenantAccessDeniedError("cannot check", reason="denylist_unavailable")
    )
    assert response.status_code == 503, (
        "a transient backend outage would log every active user out and send them "
        "to a login page that cannot work until the backend returns"
    )


def test_retryable_response_advertises_retry_after():
    response = _response_for(
        TenantAccessDeniedError("cannot check", reason="denylist_unavailable")
    )
    assert response.headers.get("Retry-After") == "5"


def test_retryable_response_body_is_marked_retryable():
    import json

    response = _response_for(
        TenantAccessDeniedError("cannot check", reason="denylist_unavailable")
    )
    body = json.loads(response.body.decode("utf-8"))
    assert body["retryable"] is True
    assert body["code"] == 503


def test_unknown_status_response_does_not_leak_internals():
    """The outward message must not describe the backend topology."""
    response = _response_for(
        TenantAccessDeniedError(
            "Token introspection against http://backend:8080/api/auth/me returned HTTP 500",
            reason="denylist_unavailable",
        )
    )
    body = response.body.decode("utf-8")
    assert "backend:8080" not in body
    assert "introspection" not in body.lower()
