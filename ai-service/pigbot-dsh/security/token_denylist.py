# -*- coding: utf-8 -*-
"""
PigBot DSH - Token revocation
=============================

The Java backend gained a token denylist: `POST /auth/logout` writes the
token's `jti` into `token_denylist`, and its filter refuses any token whose
`jti` is listed. That fixed logout *for the Java backend only*.

This service is reached directly by the browser. The dev-server proxy sends
`/api/v1/**` here and only `/api/**` to Java, so a PigBot conversation never
passes through the Java filter. Without the check below, logging out revoked
the token for every screen except the chat assistant, which kept answering
with the revoked credential until it expired -- up to two hours. A partially
enforced revocation is worse than none, because the logout button looks like
it worked.

Java is the authority on revocation, and this service already depends on the
Java API for every piece of business data it serves. So rather than give this
process credentials to the auth store, it *introspects*: present the same
bearer token to `GET /auth/me` and let Java answer. A revoked token gets 401
there, so it gets refused here.

Two consequences worth stating plainly:

* **Positive results are cached briefly** (default 30s). Without a cache, a
  chat turn that calls four tools would introspect four times. The cost is a
  bounded propagation delay: a token revoked in Java keeps working here for at
  most the TTL. Negative results are never cached -- a refusal takes effect
  immediately and is not remembered, so a transient 401 cannot lock a user out
  past the next request.
* **Introspection failure refuses the request.** Same reasoning as the Java
  side: treating "cannot check" as "not revoked" turns one network blip into a
  window where every revoked token works again.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from typing import Dict, Optional, Protocol

logger = logging.getLogger("pigbot_dsh.token_denylist")

#: Introspection endpoint on the Java backend. Requires the token itself, so it
#: cannot be used to probe the revocation status of an arbitrary jti.
_INTROSPECT_PATH = "/auth/me"

_DEFAULT_CACHE_TTL_SECONDS = 30.0
_DEFAULT_TIMEOUT_SECONDS = 3.0


class TokenDenylistUnavailableError(RuntimeError):
    """
    Revocation status could not be determined.

    Distinct from `AuthenticationError`, which means the credential itself is
    bad and the caller could fix it by logging in again. This is an
    infrastructure fault the caller can do nothing about.

    It exists as its own type so that "cannot reach the authority" has to be
    handled explicitly and cannot slide into
    ``except Exception: return False`` -- which would read as "not revoked"
    and silently disable revocation for the duration of the outage.
    """


class TokenDenylist(Protocol):
    """Contract mirroring `com.liangtouwu.common.security.TokenDenylist`."""

    def is_revoked(self, jti: str, token: Optional[str] = None) -> bool:
        """
        Whether this token has been revoked.

        :param jti: token id, used as the cache key
        :param token: the raw bearer token, required by implementations that
                      introspect against the issuing authority
        :raises TokenDenylistUnavailableError: when the answer is unknown
        """
        ...


class NullTokenDenylist:
    """
    No revocation checking.

    Kept for local development and for the offline test suite, where there is
    no Java backend to ask. It is refused in production by
    :func:`get_token_denylist` -- a build that accepts revoked tokens should
    not be reachable by configuration alone.
    """

    def is_revoked(self, jti: str, token: Optional[str] = None) -> bool:
        return False


class HttpIntrospectionDenylist:
    """
    Asks the Java backend whether a token is still accepted.

    Note what is *not* here: no `revoke`, no `purge_expired`. This service does
    not own the denylist and must not write to it. Revocation happens at
    `POST /auth/logout` on the backend; duplicating that here would create a
    second path to a security-relevant write with no audit trail on the
    authoritative side.
    """

    def __init__(
        self,
        base_url: str,
        cache_ttl_seconds: float = _DEFAULT_CACHE_TTL_SECONDS,
        timeout_seconds: float = _DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._cache_ttl = max(0.0, cache_ttl_seconds)
        self._timeout = timeout_seconds
        # jti -> monotonic deadline until which the token is known-good.
        self._accepted: Dict[str, float] = {}
        self._lock = threading.Lock()

    # -- cache ---------------------------------------------------------------

    def _cached_ok(self, jti: str) -> bool:
        if not jti or self._cache_ttl <= 0:
            return False
        now = time.monotonic()
        with self._lock:
            deadline = self._accepted.get(jti)
            if deadline is None:
                return False
            if deadline <= now:
                del self._accepted[jti]
                return False
            return True

    def _remember_ok(self, jti: str) -> None:
        if not jti or self._cache_ttl <= 0:
            return
        now = time.monotonic()
        with self._lock:
            self._accepted[jti] = now + self._cache_ttl
            # Bound the map. Entries are only useful until their deadline, and
            # without this a long-lived process accumulates one per token it
            # has ever seen.
            if len(self._accepted) > 4096:
                self._accepted = {
                    key: value for key, value in self._accepted.items() if value > now
                }

    def _forget(self, jti: str) -> None:
        if not jti:
            return
        with self._lock:
            self._accepted.pop(jti, None)

    # -- introspection -------------------------------------------------------

    def is_revoked(self, jti: str, token: Optional[str] = None) -> bool:
        if not token:
            # Nothing to introspect with. Do not claim the token is fine.
            raise TokenDenylistUnavailableError(
                "Cannot check revocation without the raw bearer token"
            )
        if self._cached_ok(jti):
            return False

        import httpx  # imported lazily so the module stays importable offline

        url = f"{self._base_url}{_INTROSPECT_PATH}"
        try:
            response = httpx.get(
                url,
                headers={"Authorization": f"Bearer {token}"},
                timeout=self._timeout,
            )
        except Exception as exc:  # network layer: connect, DNS, timeout, TLS
            raise TokenDenylistUnavailableError(
                f"Token introspection against {url} failed: {type(exc).__name__}"
            ) from exc

        if response.status_code == 200:
            self._remember_ok(jti)
            return False

        if response.status_code in (401, 403):
            # The authority refuses this token. It may be revoked, expired, or
            # issued under a different key; from here they are the same answer.
            self._forget(jti)
            logger.info(
                "[AUTH] Backend refused token jti=%s (HTTP %s); treating as revoked",
                jti,
                response.status_code,
            )
            return True

        # 5xx, or anything unexpected: the authority did not answer the
        # question. Refusing costs a re-login; assuming "fine" reopens every
        # revoked token for the length of the incident.
        raise TokenDenylistUnavailableError(
            f"Token introspection against {url} returned HTTP {response.status_code}"
        )


# ---------------------------------------------------------------------------
# Wiring
# ---------------------------------------------------------------------------

_instance: Optional[TokenDenylist] = None
_instance_lock = threading.Lock()


def _env(name: str, default: str = "") -> str:
    return str(os.getenv(name, default) or "").strip()


def _revocation_enabled() -> bool:
    """
    Whether to check revocation at all.

    Defaults to on whenever a backend URL is configured. Turning it off is an
    explicit act (`PIGBOT_TOKEN_REVOCATION_CHECK=false`) and is refused in
    production.
    """
    raw = _env("PIGBOT_TOKEN_REVOCATION_CHECK", "true").lower()
    return raw not in ("false", "0", "no", "off")


def get_token_denylist() -> TokenDenylist:
    """
    Resolve the process-wide denylist, building it on first use.

    Refuses to start in production without a working implementation, following
    the same rule as the Java `SecurityConfig`: a service that cannot enforce
    logout should fail loudly rather than serve revoked credentials.
    """
    global _instance
    if _instance is not None:
        return _instance

    with _instance_lock:
        if _instance is not None:
            return _instance

        from .auth import AuthConfigurationError, is_production

        production = is_production()
        base_url = _env("PIGBOT_JAVA_API_BASE_URL") or _env("JAVA_API_BASE_URL")
        enabled = _revocation_enabled()

        if not enabled:
            if production:
                raise AuthConfigurationError(
                    "PIGBOT_TOKEN_REVOCATION_CHECK=false is refused in production: "
                    "logging out would not stop this service from accepting the "
                    "revoked token until it expires."
                )
            logger.warning(
                "[AUTH] Token revocation checking is disabled. Logout will not "
                "take effect on this service."
            )
            _instance = NullTokenDenylist()
            return _instance

        if not base_url:
            if production:
                raise AuthConfigurationError(
                    "PIGBOT_JAVA_API_BASE_URL must be set in production: without it "
                    "this service cannot ask the backend whether a token was revoked, "
                    "and logout would not apply to the assistant endpoints."
                )
            logger.warning(
                "[AUTH] PIGBOT_JAVA_API_BASE_URL is unset; revocation checking is "
                "inactive. Logout will not take effect on this service."
            )
            _instance = NullTokenDenylist()
            return _instance

        ttl = _read_float("PIGBOT_TOKEN_REVOCATION_CACHE_TTL", _DEFAULT_CACHE_TTL_SECONDS)
        timeout = _read_float("PIGBOT_TOKEN_INTROSPECT_TIMEOUT", _DEFAULT_TIMEOUT_SECONDS)

        logger.info(
            "[AUTH] Token revocation checking active via %s%s (cache %.0fs)",
            base_url,
            _INTROSPECT_PATH,
            ttl,
        )
        _instance = HttpIntrospectionDenylist(base_url, ttl, timeout)
        return _instance


def _read_float(name: str, default: float) -> float:
    raw = _env(name)
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        logger.warning("[AUTH] %s=%r is not a number; using %.1f", name, raw, default)
        return default
    return value if value >= 0 else default


def set_token_denylist(denylist: Optional[TokenDenylist]) -> None:
    """Override the process-wide instance. For tests and explicit wiring."""
    global _instance
    with _instance_lock:
        _instance = denylist


def reset_token_denylist() -> None:
    """Drop the cached instance so the next call re-reads the environment."""
    set_token_denylist(None)
