# -*- coding: utf-8 -*-
"""
PigBot DSH - Verified Identity & JWT Authentication
==================================================
Replaces the previous "trust the X-* request headers" model with cryptographic
verification of a JWT issued by the Spring Boot auth service.

Claim contract (shared with `backend/.../JwtUtils.java`):
    sub      -> user_id
    tid      -> tenant_id
    role     -> single role name (ADMIN / VET / TECHNICIAN / FARMER / GUEST)
    perms    -> optional list of fine-grained permission strings
    channel  -> optional origin channel (web / qq / voice / api)
    iss/exp/iat standard registered claims

Security posture:
  * Default mode is strict JWT verification. A request without a valid,
    unexpired, correctly-signed token is rejected.
  * `PIGBOT_AUTH_MODE=dev_insecure_headers` restores the legacy header-trust
    behaviour for local development and the existing test-suite. It is opt-in,
    logs a loud warning on every use, and refuses to activate when
    `PIGBOT_ENV=production`.
  * The signing secret has no source-code default. In JWT mode a missing
    secret is a startup/verification error, never a silent fallback.
"""

from __future__ import annotations

import logging
import os
import time
import uuid
from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Optional

import jwt
from jwt import ExpiredSignatureError, InvalidSignatureError, InvalidTokenError

logger = logging.getLogger("pigbot_dsh.security.auth")

AUTH_MODE_JWT = "jwt"
AUTH_MODE_DEV_HEADERS = "dev_insecure_headers"

_MIN_SECRET_LENGTH = 32
_KNOWN_ROLES = {"ADMIN", "VET", "TECHNICIAN", "FARMER", "GUEST"}

# Fallback `iss` value when PIGBOT_JWT_ISSUER is unset. Kept in sync with the
# Spring Boot issuer so tokens from either side remain attributable.
DEFAULT_ISSUER = "liangtouwu-auth"

class AuthConfigurationError(RuntimeError):
    """Raised when authentication is misconfigured (e.g. missing/weak secret)."""


class AuthenticationError(Exception):
    """Raised when a request carries no valid verified identity."""

    def __init__(self, message: str = "Authentication required", *, reason: str = "missing_token"):
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class VerifiedIdentity:
    """
    The result of successfully verifying a caller's credentials.

    This is the *only* sanctioned source of user_id / tenant_id / role.
    Nothing downstream (LLM, tool arguments, request body) may override it.
    """

    user_id: str
    tenant_id: str
    role: str = "FARMER"
    permissions: List[str] = field(default_factory=list)
    channel: str = "web"
    token_id: Optional[str] = None
    expires_at: Optional[float] = None

    #: Session start (`ses` claim), epoch seconds. Distinct from `iat`, which
    #: moves forward on every renewal; this stays pinned to the first login so
    #: Java's `/auth/refresh` can enforce an absolute session cap. `None` for
    #: tokens issued before the claim existed, and for dev-header identities.
    session_started_at: Optional[float] = None

    verified: bool = True
    auth_mode: str = AUTH_MODE_JWT


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def is_production() -> bool:
    return _env("PIGBOT_ENV", "development").lower() in {"prod", "production"}


def get_auth_mode() -> str:
    """
    Resolve the active authentication mode.

    `dev_insecure_headers` is refused outright in production so a stray
    environment variable cannot silently disable authentication on a live farm.
    """
    mode = _env("PIGBOT_AUTH_MODE", AUTH_MODE_JWT).lower()
    if mode not in {AUTH_MODE_JWT, AUTH_MODE_DEV_HEADERS}:
        raise AuthConfigurationError(
            f"PIGBOT_AUTH_MODE must be '{AUTH_MODE_JWT}' or '{AUTH_MODE_DEV_HEADERS}', got '{mode}'"
        )
    if mode == AUTH_MODE_DEV_HEADERS and is_production():
        raise AuthConfigurationError(
            "PIGBOT_AUTH_MODE=dev_insecure_headers is forbidden when PIGBOT_ENV=production"
        )
    return mode


def get_jwt_secret() -> str:
    """
    Load the JWT signing secret. Must match the Spring Boot issuer's `jwt.secret`.

    There is deliberately no default: an unset secret raises instead of
    falling back to a well-known string that anyone could forge tokens with.
    """
    secret = _env("PIGBOT_JWT_SECRET") or _env("JWT_SECRET")
    if not secret:
        raise AuthConfigurationError(
            "PIGBOT_JWT_SECRET (or JWT_SECRET) is not set. "
            "Generate one with: python -c \"import secrets;print(secrets.token_urlsafe(48))\""
        )
    if len(secret) < _MIN_SECRET_LENGTH:
        raise AuthConfigurationError(
            f"PIGBOT_JWT_SECRET must be at least {_MIN_SECRET_LENGTH} characters "
            f"(got {len(secret)}) to resist offline brute-force of HMAC-SHA256"
        )
    return secret


def get_jwt_algorithm() -> str:
    return _env("PIGBOT_JWT_ALGORITHM", "HS256").upper()


def normalize_role(raw: Any) -> str:
    """
    Normalize a role claim to a known role. Unknown roles degrade to the
    least-privileged GUEST rather than being trusted verbatim.
    """
    role = str(raw or "").strip().upper()
    if role in _KNOWN_ROLES:
        return role
    if role:
        logger.warning("[AUTH] Unrecognized role claim '%s' downgraded to GUEST", role)
    return "GUEST"


def _resolve_session_start(claims: Dict[str, Any]) -> Optional[float]:
    """
    Read the `ses` claim, falling back to `iat`.

    Tokens minted before this claim existed have no `ses`. Treating that as
    "unknown" and refusing them would log out every active user the moment the
    change deploys; falling back to `iat` yields exactly that token's own issue
    time, which is the correct answer for a token that has never been renewed.
    """
    for key in ("ses", "iat"):
        raw = claims.get(key)
        if raw is None:
            continue
        try:
            return float(raw)
        except (TypeError, ValueError):
            logger.warning("[AUTH] Token '%s' claim is not a timestamp: %r", key, raw)
    return None


def verify_token(token: str) -> VerifiedIdentity:
    """
    Cryptographically verify a JWT and project it into a VerifiedIdentity.

    Raises AuthenticationError on any signature, expiry, or claim problem.
    """
    if not token or not isinstance(token, str):
        raise AuthenticationError("Empty bearer token", reason="missing_token")

    algorithm = get_jwt_algorithm()
    issuer = _env("PIGBOT_JWT_ISSUER")
    audience = _env("PIGBOT_JWT_AUDIENCE")

    decode_kwargs: Dict[str, Any] = {
        "key": get_jwt_secret(),
        "algorithms": [algorithm],
        "options": {"require": ["exp", "sub"]},
    }
    if issuer:
        decode_kwargs["issuer"] = issuer
    if audience:
        decode_kwargs["audience"] = audience

    try:
        claims: Dict[str, Any] = jwt.decode(token.strip(), **decode_kwargs)
    except ExpiredSignatureError as exc:
        # Distinguished from other failures so callers can prompt a token refresh
        # instead of treating an ordinary session timeout as an attack.
        logger.info("[AUTH] Token expired")
        raise AuthenticationError("Token expired", reason="expired") from exc
    except InvalidSignatureError as exc:
        # A bad signature is a forgery attempt, not a client mistake. Log loudly.
        logger.warning("[AUTH][SECURITY] Token signature verification failed")
        raise AuthenticationError("Invalid or expired token", reason="invalid_signature") from exc
    except InvalidTokenError as exc:
        # Deliberately terse outward message; details go to the log only.
        logger.warning("[AUTH] Token rejected: %s: %s", type(exc).__name__, exc)
        raise AuthenticationError("Invalid or expired token", reason="invalid_token") from exc

    user_id = str(claims.get("sub") or "").strip()
    if not user_id:
        raise AuthenticationError("Token missing 'sub' (user id) claim", reason="invalid_claims")

    tenant_id = str(claims.get("tid") or claims.get("tenant_id") or "").strip()
    if not tenant_id:
        raise AuthenticationError("Token missing 'tid' (tenant id) claim", reason="invalid_claims")

    raw_perms = claims.get("perms") or claims.get("permissions") or []
    if isinstance(raw_perms, str):
        permissions = [p.strip() for p in raw_perms.split(",") if p.strip()]
    elif isinstance(raw_perms, (list, tuple)):
        permissions = [str(p).strip() for p in raw_perms if str(p).strip()]
    else:
        permissions = []

    return VerifiedIdentity(
        user_id=user_id,
        tenant_id=tenant_id,
        role=normalize_role(claims.get("role")),
        permissions=permissions,
        channel=str(claims.get("channel") or "web").strip().lower() or "web",
        token_id=claims.get("jti"),
        expires_at=float(claims["exp"]) if claims.get("exp") is not None else None,
        session_started_at=_resolve_session_start(claims),
        verified=True,
        auth_mode=AUTH_MODE_JWT,
    )


def mint_token(
    user_id: str,
    tenant_id: str,
    role: str = "FARMER",
    permissions: Optional[List[str]] = None,
    channel: str = "web",
    ttl_seconds: int = 3600,
    secret: Optional[str] = None,
    session_started_at: Optional[int] = None,
) -> str:
    """
    Issue a token using the same claim contract the Java service uses.

    Intended for local development, integration tests, and service-to-service
    callers that legitimately hold the signing secret. Production user login
    is issued by the Spring Boot `/auth/login` endpoint.

    :param session_started_at: epoch seconds of the original login, written as
        `ses`. Defaults to now, which is right for a fresh login and for the
        short-lived service-account tokens this module mints. Java's
        `/auth/refresh` reads it to enforce an absolute session cap, and
        deliberately carries the *original* value forward on each renewal --
        resetting it would let a session extend forever.
    """
    now = int(time.time())
    payload: Dict[str, Any] = {
        "sub": user_id,
        "tid": tenant_id,
        "role": normalize_role(role),
        "perms": permissions or [],
        "channel": channel,
        "iat": now,
        "exp": now + int(ttl_seconds),
        # Session start, distinct from `iat`: `iat` moves forward on every
        # renewal, this one stays pinned to the first login.
        "ses": now if session_started_at is None else int(session_started_at),
        # Unique token id: audit correlation, and the key the revocation
        # denylist is stored under (see token_denylist.py).
        "jti": uuid.uuid4().hex,
    }
    # `iss` is always emitted so tokens are attributable even when no explicit
    # issuer is configured; verification only enforces it when PIGBOT_JWT_ISSUER is set.
    payload["iss"] = _env("PIGBOT_JWT_ISSUER") or DEFAULT_ISSUER
    audience = _env("PIGBOT_JWT_AUDIENCE")
    if audience:
        payload["aud"] = audience

    return jwt.encode(payload, secret or get_jwt_secret(), algorithm=get_jwt_algorithm())


def _bearer_from_headers(headers: Dict[str, str]) -> Optional[str]:
    raw = headers.get("authorization") or headers.get("Authorization") or ""
    if not raw:
        return None
    parts = raw.split(None, 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return None


def _reject_if_revoked(identity: "VerifiedIdentity", token: str) -> None:
    """
    Refuse a token that the issuing backend has revoked.

    Deliberately *not* inside `verify_token`: that function is pure signature
    and claim checking, used by the test suite and by token-minting round trips.
    Putting a network call there would make every unit test that touches a
    token depend on a running backend.

    A missing `jti` cannot be revoked. That is a defect at the issuer -- both
    this service and the Java backend always write one -- so it is logged
    rather than passed over in silence.
    """
    if not identity.verified:
        return

    jti = identity.token_id
    if not jti:
        logger.warning(
            "[AUTH] Token has no jti; revocation cannot be checked for user=%s",
            identity.user_id,
        )
        return

    from .token_denylist import TokenDenylistUnavailableError, get_token_denylist

    try:
        revoked = get_token_denylist().is_revoked(jti, token)
    except TokenDenylistUnavailableError as exc:
        # Refuse rather than assume. See the module docstring in
        # token_denylist.py for why this direction is the safe one.
        logger.error("[AUTH] Revocation status unknown, refusing request: %s", exc)
        raise AuthenticationError(
            "Cannot verify credential status, please retry",
            reason="denylist_unavailable",
        ) from exc

    if revoked:
        logger.info(
            "[AUTH] Refused revoked token jti=%s user=%s tenant=%s",
            jti,
            identity.user_id,
            identity.tenant_id,
        )
        raise AuthenticationError("Token has been revoked", reason="revoked")


def authenticate_headers(headers: Dict[str, str]) -> VerifiedIdentity:
    """
    Resolve a VerifiedIdentity from inbound HTTP/SSE headers.

    JWT mode (default): requires `Authorization: Bearer <token>`.
    Dev mode: reconstructs identity from X-* headers, exactly as the legacy
    implementation did, but flags the identity as unverified so audit records
    can tell the difference.
    """
    lowered = {str(k).lower(): v for k, v in (headers or {}).items()}
    mode = get_auth_mode()

    if mode == AUTH_MODE_DEV_HEADERS:
        user_id = str(lowered.get("x-user-id") or "").strip()
        if not user_id:
            raise AuthenticationError(
                "Missing mandatory 'X-User-ID' header", reason="missing_token"
            )
        tenant_id = str(lowered.get("x-tenant-id") or "").strip() or "tenant_default"
        logger.warning(
            "[AUTH][INSECURE] dev_insecure_headers mode accepted self-asserted identity "
            "user=%s tenant=%s role=%s - NEVER enable this in production",
            user_id,
            tenant_id,
            lowered.get("x-role", "FARMER"),
        )
        return VerifiedIdentity(
            user_id=user_id,
            tenant_id=tenant_id,
            role=normalize_role(lowered.get("x-role") or "FARMER"),
            permissions=[],
            channel=str(lowered.get("x-channel") or "web").lower(),
            verified=False,
            auth_mode=AUTH_MODE_DEV_HEADERS,
        )

    token = _bearer_from_headers(lowered)
    if not token:
        raise AuthenticationError(
            "Missing 'Authorization: Bearer <token>' header", reason="missing_token"
        )
    identity = verify_token(token)
    _reject_if_revoked(identity, token)

    # The channel is presentation metadata, not a privilege, so an explicit
    # header may refine it. Identity fields are never taken from headers.
    header_channel = str(lowered.get("x-channel") or "").strip().lower()
    if header_channel and header_channel != identity.channel:
        # dataclasses.replace copies every other field. Listing them by hand
        # here means each new field has to be remembered in two places, and
        # forgetting one silently drops it -- which for `session_started_at`
        # would quietly disable the session cap for any request carrying an
        # X-Channel header.
        identity = replace(identity, channel=header_channel)
    return identity
