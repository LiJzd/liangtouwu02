# -*- coding: utf-8 -*-
"""
Tests for the cryptographic identity layer (security/auth.py).

These cover the attack surface that the previous header-trust model left wide open:
forged identity, escalated role, cross-tenant impersonation, expired credentials,
and misconfiguration that would silently disable auth in production.
"""

import time

import jwt as pyjwt
import pytest

from security.auth import (
    AUTH_MODE_DEV_HEADERS,
    AUTH_MODE_JWT,
    AuthConfigurationError,
    AuthenticationError,
    VerifiedIdentity,
    authenticate_headers,
    get_auth_mode,
    get_jwt_secret,
    mint_token,
    normalize_role,
    verify_token,
)

SECRET = "pigbot_dsh_unit_test_signing_secret_key_v1"


# --------------------------------------------------------------------------
# Round trip
# --------------------------------------------------------------------------

def test_mint_and_verify_round_trip(jwt_auth_mode):
    token = mint_token(
        user_id="vet_zhang",
        tenant_id="tenant_jinhua_02",
        role="VET",
        permissions=["pig:read", "pig:diagnose"],
        channel="web",
        secret=SECRET,
    )
    identity = verify_token(token)

    assert isinstance(identity, VerifiedIdentity)
    assert identity.user_id == "vet_zhang"
    assert identity.tenant_id == "tenant_jinhua_02"
    assert identity.role == "VET"
    assert identity.permissions == ["pig:read", "pig:diagnose"]
    assert identity.channel == "web"
    assert identity.verified is True
    assert identity.auth_mode == AUTH_MODE_JWT
    assert identity.token_id, "jti must be present for replay/revocation tracking"
    assert identity.expires_at and identity.expires_at > time.time()


def test_claim_contract_matches_java_side(jwt_auth_mode):
    """The Java backend mints with these exact claim names; keep them pinned."""
    token = mint_token(
        user_id="u1", tenant_id="t1", role="ADMIN", permissions=["*"], secret=SECRET
    )
    raw = pyjwt.decode(token, SECRET, algorithms=["HS256"])
    assert raw["sub"] == "u1"
    assert raw["tid"] == "t1"
    assert raw["role"] == "ADMIN"
    assert raw["perms"] == ["*"]
    for required in ("exp", "iat", "jti", "iss"):
        assert required in raw, f"missing standard claim: {required}"


# --------------------------------------------------------------------------
# Rejection paths
# --------------------------------------------------------------------------

def test_forged_signature_rejected(jwt_auth_mode):
    forged = mint_token(
        user_id="attacker", tenant_id="tenant_victim", role="ADMIN",
        secret="a_completely_different_signing_secret_x",
    )
    with pytest.raises(AuthenticationError) as exc:
        verify_token(forged)
    assert exc.value.reason == "invalid_signature"


def test_expired_token_rejected(jwt_auth_mode):
    token = mint_token(
        user_id="u1", tenant_id="t1", role="FARMER", ttl_seconds=-10, secret=SECRET
    )
    with pytest.raises(AuthenticationError) as exc:
        verify_token(token)
    assert exc.value.reason == "expired"


def test_unsigned_alg_none_token_rejected(jwt_auth_mode):
    """Classic JWT downgrade attack: alg=none must never be accepted."""
    unsigned = pyjwt.encode(
        {"sub": "attacker", "tid": "tenant_victim", "role": "ADMIN",
         "exp": int(time.time()) + 600},
        key="",
        algorithm="none",
    )
    with pytest.raises(AuthenticationError):
        verify_token(unsigned)


def test_token_missing_required_claims_rejected(jwt_auth_mode):
    no_sub = pyjwt.encode({"tid": "t1", "exp": int(time.time()) + 600}, SECRET, algorithm="HS256")
    with pytest.raises(AuthenticationError):
        verify_token(no_sub)


def test_garbage_token_rejected(jwt_auth_mode):
    with pytest.raises(AuthenticationError):
        verify_token("not-a-jwt-at-all")


# --------------------------------------------------------------------------
# Header authentication
# --------------------------------------------------------------------------

def test_authenticate_headers_requires_bearer_in_jwt_mode(jwt_auth_mode):
    with pytest.raises(AuthenticationError) as exc:
        authenticate_headers({"X-User-ID": "farmer_li", "X-Role": "ADMIN"})
    assert exc.value.reason == "missing_token"


def test_authenticate_headers_accepts_bearer(jwt_auth_mode):
    token = mint_token(user_id="farmer_li", tenant_id="t_jh", role="FARMER", secret=SECRET)
    identity = authenticate_headers({"authorization": f"Bearer {token}"})
    assert identity.user_id == "farmer_li"
    assert identity.verified is True


def test_authenticate_headers_case_insensitive_and_scheme_strict(jwt_auth_mode):
    token = mint_token(user_id="farmer_li", tenant_id="t_jh", role="FARMER", secret=SECRET)
    # Header name casing must not matter (ASGI lowercases; Flask/others do not).
    assert authenticate_headers({"AUTHORIZATION": f"bearer {token}"}).user_id == "farmer_li"
    # A bare token without the scheme is not a valid Authorization header.
    with pytest.raises(AuthenticationError):
        authenticate_headers({"Authorization": token})


def test_dev_header_mode_marks_identity_unverified(dev_header_auth_mode):
    identity = authenticate_headers({
        "X-User-ID": "farmer_li",
        "X-Tenant-ID": "tenant_jinhua",
        "X-Role": "FARMER",
        "X-Channel": "qq",
    })
    assert identity.user_id == "farmer_li"
    assert identity.tenant_id == "tenant_jinhua"
    assert identity.channel == "qq"
    assert identity.verified is False
    assert identity.auth_mode == AUTH_MODE_DEV_HEADERS


def test_dev_header_mode_still_requires_user_id(dev_header_auth_mode):
    with pytest.raises(AuthenticationError):
        authenticate_headers({"X-Tenant-ID": "tenant_jinhua"})


# --------------------------------------------------------------------------
# Misconfiguration guards
# --------------------------------------------------------------------------

def test_dev_header_mode_refused_in_production(monkeypatch):
    monkeypatch.setenv("PIGBOT_AUTH_MODE", AUTH_MODE_DEV_HEADERS)
    monkeypatch.setenv("PIGBOT_ENV", "production")
    with pytest.raises(AuthConfigurationError):
        get_auth_mode()


def test_missing_secret_is_configuration_error(monkeypatch):
    monkeypatch.delenv("PIGBOT_JWT_SECRET", raising=False)
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(AuthConfigurationError):
        get_jwt_secret()


def test_short_secret_is_configuration_error(monkeypatch):
    monkeypatch.setenv("PIGBOT_JWT_SECRET", "too_short")
    with pytest.raises(AuthConfigurationError):
        get_jwt_secret()


def test_unknown_role_downgrades_to_guest():
    assert normalize_role("SUPER_DUPER_ADMIN") == "GUEST"
    assert normalize_role("vet") == "VET"
    assert normalize_role("  admin  ") == "ADMIN"
    assert normalize_role(None) == "GUEST"
    assert normalize_role("") == "GUEST"
