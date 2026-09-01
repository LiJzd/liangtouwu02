# -*- coding: utf-8 -*-
"""
Cross-stack token interop (Java -> Python)
==========================================

Identity is issued by the Spring Boot service and consumed here, so the two
implementations of the claim contract have to agree exactly. The failure mode
worth guarding against is not "one side is broken" -- it is both sides passing
their own unit tests while rejecting each other's tokens. A renamed claim, a
different algorithm, or a different key-derivation step would do it.

So this pins a token *actually minted by* `backend/.../util/JwtUtils.java` and
asserts `verify_token()` reads every field back. The mirror-image test lives in
`backend/liangtouwu-common/src/test/java/.../JwtCrossStackCompatibilityTest.java`
and pins a real PyJWT-minted token; both share the secret below.
"""

from __future__ import annotations

import pytest

from security.auth import AuthenticationError, verify_token

#: Shared with the Java side's `JwtCrossStackCompatibilityTest.SHARED_TEST_SECRET`
#: and with `conftest.TEST_JWT_SECRET`. Test-only; never a runtime value.
SHARED_TEST_SECRET = "liangtouwu_unit_test_signing_secret_key_v1"
SHARED_TEST_ISSUER = "liangtouwu-auth"

#: Minted by JwtUtils.generateToken("java_user_7", "tenant_java_9", "ADMIN",
#: ["farm:stats", "pig:read"], "api") with a ten-year TTL so the fixture does
#: not rot. Note the header is `{"alg":"HS256"}` with no `typ` -- JJWT omits it,
#: PyJWT emits it. Neither side may require the other's exact header.
JAVA_MINTED_TOKEN = (
    "eyJhbGciOiJIUzI1NiJ9"
    ".eyJ0aWQiOiJ0ZW5hbnRfamF2YV85Iiwicm9sZSI6IkFETUlOIiwicGVybXMiOlsiZmFybTpzdGF0cyIsInBpZzpy"
    "ZWFkIl0sImNoYW5uZWwiOiJhcGkiLCJzdWIiOiJqYXZhX3VzZXJfNyIsImlhdCI6MTc4ODIzNDY2OSwiZXhwIjoy"
    "MTAzNTk0NjY5LCJqdGkiOiI4YTAzNWFhZDJiNzI0YjIzOTc5MGYyM2NlNTdmZjM4ZiIsImlzcyI6ImxpYW5ndG91"
    "d3UtYXV0aCJ9"
    ".kG7224mi79boXnAAqX4DAZiyX-tvGdESd4wNt9NkqSA"
)


@pytest.fixture
def java_interop_env(monkeypatch):
    """Point the verifier at the shared cross-stack test secret and issuer."""
    monkeypatch.setenv("PIGBOT_AUTH_MODE", "jwt")
    monkeypatch.setenv("PIGBOT_JWT_SECRET", SHARED_TEST_SECRET)
    monkeypatch.setenv("PIGBOT_JWT_ISSUER", SHARED_TEST_ISSUER)
    monkeypatch.delenv("PIGBOT_JWT_AUDIENCE", raising=False)


class TestJavaTokenInterop:
    """Java-issued tokens must be fully readable here."""

    def test_java_minted_token_verifies(self, java_interop_env):
        identity = verify_token(JAVA_MINTED_TOKEN)

        assert identity.user_id == "java_user_7", "sub -> user_id"
        assert identity.tenant_id == "tenant_java_9", "tid -> tenant_id"
        assert identity.role == "ADMIN"
        assert identity.permissions == ["farm:stats", "pig:read"], "perms preserved in order"
        assert identity.channel == "api"
        assert identity.token_id == "8a035aad2b724b239790f23ce57ff38f", "jti -> token_id"
        assert identity.verified is True
        assert identity.expires_at is not None

    def test_java_token_rejected_under_a_different_secret(self, monkeypatch):
        """A token is only as good as the shared secret; a mismatch must not pass."""
        monkeypatch.setenv("PIGBOT_AUTH_MODE", "jwt")
        monkeypatch.setenv("PIGBOT_JWT_SECRET", "an_entirely_different_secret_key_32b+")
        monkeypatch.setenv("PIGBOT_JWT_ISSUER", SHARED_TEST_ISSUER)

        with pytest.raises(AuthenticationError) as excinfo:
            verify_token(JAVA_MINTED_TOKEN)
        assert excinfo.value.reason == "invalid_signature"

    def test_java_token_rejected_when_issuer_disagrees(self, monkeypatch):
        """Both sides configure the same `iss`; a mismatch means a foreign issuer."""
        monkeypatch.setenv("PIGBOT_AUTH_MODE", "jwt")
        monkeypatch.setenv("PIGBOT_JWT_SECRET", SHARED_TEST_SECRET)
        monkeypatch.setenv("PIGBOT_JWT_ISSUER", "some-other-service")

        with pytest.raises(AuthenticationError):
            verify_token(JAVA_MINTED_TOKEN)

    def test_header_without_typ_is_accepted(self, java_interop_env):
        """
        JJWT omits the optional `typ` header where PyJWT emits it. RFC 7519 makes
        `typ` optional, so neither side may insist on the other's exact header --
        this asserts the Java-shaped header specifically.
        """
        import base64
        import json

        header_segment = JAVA_MINTED_TOKEN.split(".")[0]
        padded = header_segment + "=" * (-len(header_segment) % 4)
        header = json.loads(base64.urlsafe_b64decode(padded))

        assert header["alg"] == "HS256"
        assert "typ" not in header, "fixture should exercise the no-typ Java header"
        # And it still verifies.
        assert verify_token(JAVA_MINTED_TOKEN).user_id == "java_user_7"
