# -*- coding: utf-8 -*-
"""
PigBot DSH - High-Risk IoT Action Approval Hard Gate
===================================================
Enforces two-man rule / human-in-the-loop verification for L3 physical device control.
Generates cryptographically signed ApprovalTicket (HMAC-SHA256, 300s TTL) and validates
tamper-proof ApprovalReceipt with replay attack defense before hardware actuation.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import secrets
import threading
import time
import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Protocol, Tuple
from pydantic import BaseModel, ConfigDict, Field

logger = logging.getLogger("pigbot_dsh.security.approval_gate")

DEFAULT_TTL_SECONDS = 300
_MIN_SECRET_LENGTH = 32

# Wire format for an approval credential: "DSHAPv1.<ticket_id>.<receipt_signature>".
# A single opaque string so it can travel in the tool's `approval_token` argument
# without changing every tool schema.
TOKEN_PREFIX = "DSHAPv1"
TOKEN_SEPARATOR = "."


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def is_production() -> bool:
    return _env("PIGBOT_ENV", "development").lower() in {"prod", "production"}


class ApprovalConfigurationError(Exception):
    """Raised when the approval gate is misconfigured (e.g. missing secret)."""


def require_second_person() -> bool:
    """
    Whether the two-person rule is enforced (approver must differ from requester).

    Default off: a single-operator farm would otherwise be locked out of its own
    hardware. Sites with more than one member of staff should set
    `DSH_APPROVAL_REQUIRE_SECOND_PERSON=1`.
    """
    return _env("DSH_APPROVAL_REQUIRE_SECOND_PERSON", "0").lower() in {
        "1", "true", "yes", "on",
    }


# Generated once per process when no secret is configured outside production.
# Ephemeral on purpose: tickets must not survive a restart under a guessable key.
_EPHEMERAL_SECRET: Optional[str] = None
_EPHEMERAL_LOCK = threading.Lock()


def get_approval_secret() -> str:
    """
    Load the HMAC signing secret for approval tickets and receipts.

    There is deliberately no hardcoded default. The previous
    `DEFAULT_SECRET_KEY = "liangtouwu_iot_approval_secret_2026"` was committed to
    the repository, so anyone with the source could forge a receipt and actuate
    farm hardware.

    Outside production a random per-process secret is generated so local
    development works without setup; in production an unset secret is fatal.
    """
    global _EPHEMERAL_SECRET

    secret = _env("PIGBOT_APPROVAL_SECRET") or _env("DSH_APPROVAL_SECRET")
    if secret:
        if len(secret) < _MIN_SECRET_LENGTH:
            raise ApprovalConfigurationError(
                f"PIGBOT_APPROVAL_SECRET must be at least {_MIN_SECRET_LENGTH} characters "
                f"(got {len(secret)}) to resist offline brute-force of HMAC-SHA256"
            )
        return secret

    if is_production():
        raise ApprovalConfigurationError(
            "PIGBOT_APPROVAL_SECRET is not set. L3 hardware approval cannot be "
            "signed with an implicit key in production. Generate one with: "
            "python -c \"import secrets;print(secrets.token_urlsafe(48))\""
        )

    with _EPHEMERAL_LOCK:
        if _EPHEMERAL_SECRET is None:
            _EPHEMERAL_SECRET = secrets.token_urlsafe(48)
            logger.warning(
                "[APPROVAL GATE] PIGBOT_APPROVAL_SECRET is unset; using an ephemeral "
                "per-process key. Approval tickets will not survive a restart. "
                "Set PIGBOT_APPROVAL_SECRET before deploying."
            )
    return _EPHEMERAL_SECRET


class ApprovalStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    CONSUMED = "CONSUMED"


class ApprovalGateError(Exception):
    """Base exception for approval gate errors."""
    pass


class InvalidTicketError(ApprovalGateError):
    """Raised when an approval ticket signature is invalid or tampered with."""
    pass


class TicketExpiredError(ApprovalGateError):
    """Raised when an approval ticket has expired past its TTL."""
    pass


class InvalidReceiptError(ApprovalGateError):
    """Raised when an approval receipt is invalid, tampered with, or replayed."""
    pass


class UnauthorizedApproverError(ApprovalGateError):
    """
    Raised when the approver is not entitled to approve this ticket: wrong role,
    a different tenant, or the requester approving their own request.
    """
    pass


class TicketStore(Protocol):
    """
    Persistence boundary for tickets.

    In-process dict is the default. A multi-worker deployment needs a shared
    store, otherwise a ticket minted by worker A is unknown to worker B and
    single-use consumption is not actually enforced across the fleet — see
    `InMemoryTicketStore` notes.
    """

    def put(self, ticket: "ApprovalTicket") -> None: ...

    def get(self, ticket_id: str) -> Optional["ApprovalTicket"]: ...

    def consume(self, ticket_id: str) -> bool:
        """Atomically mark consumed. Returns False if already consumed."""
        ...

    def purge_expired(self, now: float) -> int: ...


class InMemoryTicketStore:
    """
    Thread-safe in-process ticket store.

    Suitable for a single-worker deployment and for tests. Consumption is atomic
    under a lock, so a concurrent double-redeem of one ticket has exactly one
    winner *within this process*. Run more than one worker and you need a shared
    store; `PIGBOT_APPROVAL_STORE=redis` is the intended extension point.
    """

    def __init__(self, max_tickets: int = 10_000):
        self._tickets: Dict[str, ApprovalTicket] = {}
        self._consumed: Dict[str, float] = {}
        self._lock = threading.Lock()
        self._max_tickets = max_tickets

    def put(self, ticket: "ApprovalTicket") -> None:
        with self._lock:
            # Bound memory: an unauthenticated caller cannot make us grow without
            # limit, because tickets are only minted for authorized principals,
            # but an authorized client looping on a denied action still can.
            if len(self._tickets) >= self._max_tickets:
                self._purge_expired_locked(time.time())
            if len(self._tickets) >= self._max_tickets:
                oldest = min(self._tickets.values(), key=lambda t: t.created_at)
                self._tickets.pop(oldest.ticket_id, None)
                logger.warning(
                    "[APPROVAL GATE] Ticket store full (%d); evicted oldest ticket %s",
                    self._max_tickets, oldest.ticket_id,
                )
            self._tickets[ticket.ticket_id] = ticket

    def get(self, ticket_id: str) -> Optional["ApprovalTicket"]:
        with self._lock:
            return self._tickets.get(ticket_id)

    def consume(self, ticket_id: str) -> bool:
        with self._lock:
            if ticket_id in self._consumed:
                return False
            ticket = self._tickets.get(ticket_id)
            if ticket is None:
                return False
            self._consumed[ticket_id] = time.time()
            ticket.status = ApprovalStatus.CONSUMED
            return True

    def is_consumed(self, ticket_id: str) -> bool:
        with self._lock:
            return ticket_id in self._consumed

    def purge_expired(self, now: float) -> int:
        with self._lock:
            return self._purge_expired_locked(now)

    def _purge_expired_locked(self, now: float) -> int:
        stale = [tid for tid, t in self._tickets.items() if t.expires_at < now]
        for tid in stale:
            self._tickets.pop(tid, None)
        # Consumed ids are retained past ticket expiry so a replayed receipt is
        # reported as a replay rather than as an unknown ticket. They are dropped
        # only once no receipt could still be within its TTL.
        replay_horizon = now - (DEFAULT_TTL_SECONDS * 4)
        for tid in [t for t, ts in self._consumed.items() if ts < replay_horizon]:
            self._consumed.pop(tid, None)
        if stale:
            logger.debug("[APPROVAL GATE] Purged %d expired ticket(s)", len(stale))
        return len(stale)


def new_ticket_id() -> str:
    """
    Mint a ticket id.

    `TICKET_` prefix is the wire-visible convention (clients and the SSE approval
    card match on it); the old gate used `tkt_` while the registry used `TICKET_`
    for the same concept, which made tickets from the two paths non-interchangeable.
    """
    return f"TICKET_{int(time.time() * 1000)}_{uuid.uuid4().hex[:8].upper()}"


class ApprovalTicket(BaseModel):
    """
    Immutable signed ticket generated when an L3 tool invocation is attempted.
    """
    ticket_id: str = Field(
        default_factory=lambda: new_ticket_id(),
        description="工单唯一标识符",
    )
    action: str = Field(..., description="请求执行的操作 (如 'control_iot_device')")
    parameters: Dict[str, Any] = Field(..., description="操作绑定的入参")
    user_id: str = Field(..., description="申请用户 ID")
    tenant_id: str = Field(..., description="申请租户 ID")
    created_at: float = Field(default_factory=lambda: time.time(), description="创建时间戳 (秒)")
    expires_at: float = Field(..., description="过期时间戳 (秒)")
    signature: str = Field(..., description="HMAC-SHA256 防篡改签名")
    status: ApprovalStatus = Field(default=ApprovalStatus.PENDING, description="工单当前状态")
    risk_level: str = Field(default="L3", description="触发审批的风险等级")
    # Recorded when a receipt is issued. `redeem_token` needs them to rebuild the
    # receipt signature payload from a token that carries only id + signature,
    # and they are the audit trail for who authorized an actuation.
    approved_by: Optional[str] = Field(default=None, description="审批人用户 ID")
    approved_at: Optional[float] = Field(default=None, description="审批时间戳 (秒)")

    model_config = ConfigDict(extra="ignore")

    def to_card(self) -> Dict[str, Any]:
        """
        Approval payload safe to send to a client.

        Excludes `signature`: the ticket signature is a server-side integrity
        check, and echoing it to a client would let the client reconstruct
        arbitrary tickets that pass verification.
        """
        return {
            "ticket_id": self.ticket_id,
            "tool_name": self.action,
            "action": self.parameters.get("action", "DEVICE_CONTROL"),
            "device_id": self.parameters.get("device_id", "UNKNOWN"),
            "params": self.parameters.get("params", {}),
            "requested_by": self.user_id,
            "tenant_id": self.tenant_id,
            # ISO-8601 UTC on the wire: clients and the SSE approval card already
            # parse these as timestamps, and epoch floats would silently break them.
            "created_at": datetime.fromtimestamp(self.created_at, timezone.utc).isoformat(),
            "expires_at": datetime.fromtimestamp(self.expires_at, timezone.utc).isoformat(),
            "risk_level": self.risk_level,
            "status": self.status.value,
        }


class ApprovalReceipt(BaseModel):
    """
    Cryptographic receipt issued upon explicit human approval confirmation.
    """
    ticket_id: str = Field(..., description="对应的工单 ID")
    approver_user_id: str = Field(..., description="审批人用户 ID")
    granted: bool = Field(..., description="是否批准执行")
    reason: Optional[str] = Field(default=None, description="审批附言")
    timestamp: float = Field(default_factory=lambda: time.time(), description="审批时间戳 (秒)")
    signature: str = Field(..., description="HMAC-SHA256 审批确认签名")

    model_config = ConfigDict(extra="ignore")


class IoTApprovalGate:
    """
    Stateful approval gate managing ticket lifecycles, signature validation,
    and single-use replay protection.
    """
    #: Roles entitled to approve an L3 request. Deliberately narrower than the
    #: set of roles that may *request* one.
    APPROVER_ROLES = frozenset({"ADMIN", "TECHNICIAN"})

    def __init__(
        self,
        secret_key: Optional[str] = None,
        ttl_seconds: float = DEFAULT_TTL_SECONDS,
        store: Optional[TicketStore] = None,
    ):
        """
        Args:
            secret_key: HMAC key. Resolved from the environment when omitted;
                passing one explicitly is for tests and key-rotation tooling.
            ttl_seconds: Ticket lifetime.
            store: Ticket persistence. Defaults to in-process memory.
        """
        self._explicit_secret = secret_key
        self.ttl_seconds = float(ttl_seconds)
        self.store: TicketStore = store or InMemoryTicketStore()

    @property
    def secret_key(self) -> str:
        """
        Resolved lazily so the process can start without the secret and only
        fail when an L3 approval is actually attempted, and so that rotating
        the environment variable takes effect without a restart.
        """
        return self._explicit_secret or get_approval_secret()

    def _sign(self, payload_str: str) -> str:
        """Compute HMAC-SHA256 hex digest for payload string."""
        return hmac.new(
            self.secret_key.encode("utf-8"),
            payload_str.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    @staticmethod
    def _ms(ts: float) -> int:
        """
        Timestamps enter signature payloads as integer milliseconds.

        `round(ts, 3)` used to be formatted via `str()`, so a value that
        round-trips through JSON could render differently ("1.0" vs "1") and
        invalidate an otherwise valid signature.
        """
        return int(round(ts * 1000))

    def _ticket_payload(self, ticket: "ApprovalTicket") -> str:
        param_canonical = json.dumps(
            ticket.parameters, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        )
        return TOKEN_SEPARATOR.join([
            "ticket",
            ticket.ticket_id,
            ticket.action,
            param_canonical,
            ticket.user_id,
            ticket.tenant_id,
            str(self._ms(ticket.created_at)),
            str(self._ms(ticket.expires_at)),
        ])

    def _receipt_payload(
        self, ticket_id: str, approver_user_id: str, granted: bool, timestamp: float
    ) -> str:
        return TOKEN_SEPARATOR.join([
            "receipt",
            ticket_id,
            approver_user_id,
            "1" if granted else "0",
            str(self._ms(timestamp)),
        ])

    def create_ticket(
        self,
        action: str,
        parameters: Dict[str, Any],
        user_id: str,
        tenant_id: str,
        ttl_seconds: Optional[float] = None,
        risk_level: str = "L3",
    ) -> ApprovalTicket:
        """
        Generate and register a signed ApprovalTicket for an L3 operation.
        """
        now = time.time()
        ttl = float(ttl_seconds) if ttl_seconds is not None else self.ttl_seconds

        self.store.purge_expired(now)

        ticket = ApprovalTicket(
            ticket_id=new_ticket_id(),
            action=action,
            parameters=parameters,
            user_id=user_id,
            tenant_id=tenant_id,
            created_at=now,
            expires_at=now + ttl,
            signature="",
            status=ApprovalStatus.PENDING,
            risk_level=risk_level,
        )
        # Signed after construction so the payload is derived from the stored
        # field values, not from a parallel set of locals that could drift.
        ticket.signature = self._sign(self._ticket_payload(ticket))

        self.store.put(ticket)
        logger.info(
            "[APPROVAL GATE] Minted L3 ticket %s action='%s' user=%s tenant=%s ttl=%.0fs",
            ticket.ticket_id, action, user_id, tenant_id, ttl,
        )
        return ticket

    def generate_receipt(
        self,
        ticket_id: str,
        approver_user_id: str,
        granted: bool = True,
        reason: Optional[str] = None,
        approver_role: Optional[str] = None,
        approver_tenant_id: Optional[str] = None,
    ) -> ApprovalReceipt:
        """
        Generate an ApprovalReceipt for a pending ticket.

        Args:
            approver_role: Canonical role of the approver, from the verified
                token. Required to enforce `APPROVER_ROLES`.
            approver_tenant_id: Approver's tenant, from the verified token.
                Required to refuse cross-tenant approval.
        """
        ticket = self.store.get(ticket_id)
        if not ticket:
            raise InvalidTicketError(f"Ticket '{ticket_id}' not found in registry")

        now = time.time()
        if now > ticket.expires_at:
            ticket.status = ApprovalStatus.EXPIRED
            raise TicketExpiredError(f"Ticket '{ticket_id}' has expired (TTL: {self.ttl_seconds}s)")

        self._authorize_approver(
            ticket=ticket,
            approver_user_id=approver_user_id,
            approver_role=approver_role,
            approver_tenant_id=approver_tenant_id,
        )

        receipt = ApprovalReceipt(
            ticket_id=ticket_id,
            approver_user_id=approver_user_id,
            granted=granted,
            reason=reason,
            timestamp=now,
            signature=self._sign(
                self._receipt_payload(ticket_id, approver_user_id, granted, now)
            ),
        )
        if granted:
            ticket.approved_by = approver_user_id
            ticket.approved_at = receipt.timestamp
            ticket.status = ApprovalStatus.APPROVED
            self.store.put(ticket)

        logger.info(
            "[APPROVAL GATE][AUDIT] ticket=%s %s by approver=%s (requester=%s tenant=%s)",
            ticket_id, "GRANTED" if granted else "REJECTED",
            approver_user_id, ticket.user_id, ticket.tenant_id,
        )
        return receipt

    def _authorize_approver(
        self,
        ticket: "ApprovalTicket",
        approver_user_id: str,
        approver_role: Optional[str],
        approver_tenant_id: Optional[str],
    ) -> None:
        """
        Decide whether this person may approve this ticket.

        None of these checks existed before: any caller could mint a receipt for
        any ticket, including the requester approving their own L3 action.

        `approver_role`/`approver_tenant_id` are optional so existing callers
        keep working, but when omitted the role check cannot run — the controller
        passes them from the verified token.
        """
        if not approver_user_id or not approver_user_id.strip():
            raise UnauthorizedApproverError("Approver identity is required")

        if approver_tenant_id is not None and approver_tenant_id != ticket.tenant_id:
            logger.warning(
                "[APPROVAL GATE][SECURITY] Cross-tenant approval refused: "
                "approver tenant=%s ticket tenant=%s ticket=%s",
                approver_tenant_id, ticket.tenant_id, ticket.ticket_id,
            )
            raise UnauthorizedApproverError(
                "Approver belongs to a different tenant than the request"
            )

        if approver_role is not None:
            role = approver_role.strip().upper()
            if role not in self.APPROVER_ROLES:
                raise UnauthorizedApproverError(
                    f"Role '{role}' may not approve L3 actions "
                    f"(allowed: {', '.join(sorted(self.APPROVER_ROLES))})"
                )

        # Two-person rule. Off by default because a single-operator farm would
        # otherwise be unable to approve anything; on for multi-staff sites.
        if require_second_person() and approver_user_id == ticket.user_id:
            logger.warning(
                "[APPROVAL GATE][SECURITY] Self-approval refused for ticket %s (user=%s)",
                ticket.ticket_id, approver_user_id,
            )
            raise UnauthorizedApproverError(
                "Self-approval is not permitted: the approver must differ from the "
                "requester (DSH_APPROVAL_REQUIRE_SECOND_PERSON=1)"
            )

    def validate_and_consume(
        self,
        receipt: ApprovalReceipt,
    ) -> ApprovalTicket:
        """
        Validates the receipt and ticket, enforces single-use consumption,
        and transitions the ticket to CONSUMED.
        """
        ticket_id = receipt.ticket_id

        ticket = self.store.get(ticket_id)
        if not ticket:
            raise InvalidTicketError(f"Referenced ticket '{ticket_id}' does not exist")

        if ticket.status == ApprovalStatus.CONSUMED or (
            isinstance(self.store, InMemoryTicketStore) and self.store.is_consumed(ticket_id)
        ):
            raise InvalidReceiptError(
                f"Replay attack detected: Ticket '{ticket_id}' has already been consumed"
            )

        now = time.time()
        if now > ticket.expires_at:
            ticket.status = ApprovalStatus.EXPIRED
            raise TicketExpiredError(f"Ticket '{ticket_id}' has expired")

        # 1. Ticket integrity
        if not hmac.compare_digest(ticket.signature, self._sign(self._ticket_payload(ticket))):
            raise InvalidTicketError(
                "Ticket signature verification failed: corrupted or forged ticket"
            )

        # 2. Receipt integrity
        expected_receipt_sig = self._sign(
            self._receipt_payload(
                receipt.ticket_id, receipt.approver_user_id, receipt.granted, receipt.timestamp
            )
        )
        if not hmac.compare_digest(receipt.signature, expected_receipt_sig):
            raise InvalidReceiptError(
                "Receipt signature verification failed: corrupted or forged receipt"
            )

        # 3. Explicit rejection
        if not receipt.granted:
            ticket.status = ApprovalStatus.REJECTED
            raise ApprovalGateError(
                f"Approval was explicitly rejected by approver '{receipt.approver_user_id}'"
            )

        # 4. Single-use consumption.
        #
        # Atomic in the store rather than a check-then-set here, so two
        # concurrent redemptions of the same ticket cannot both actuate hardware.
        if not self.store.consume(ticket_id):
            raise InvalidReceiptError(
                f"Replay attack detected: Ticket '{ticket_id}' has already been consumed"
            )

        logger.info(
            "[APPROVAL GATE] Ticket '%s' verified & consumed. Hardware actuation authorized.",
            ticket_id,
        )
        return ticket

    # ------------------------------------------------------------------
    # Opaque token wire format
    # ------------------------------------------------------------------

    def issue_token(self, receipt: ApprovalReceipt) -> str:
        """
        Serialize a receipt into the single opaque string that tools carry in
        their `approval_token` argument.
        """
        return TOKEN_SEPARATOR.join([TOKEN_PREFIX, receipt.ticket_id, receipt.signature])

    def parse_token(self, token: Any) -> Tuple[str, str]:
        """
        Split an approval token into `(ticket_id, signature)`.

        Raises InvalidReceiptError on anything that is not a well-formed token,
        including the legacy `AUTH_APPROVED_*` / `MOCK_VALID_APPROVAL_TOKEN_ADMIN`
        strings, which were previously accepted on their shape alone.
        """
        if not isinstance(token, str) or not token.strip():
            raise InvalidReceiptError("Approval token is missing or not a string")

        parts = token.strip().split(TOKEN_SEPARATOR)
        if len(parts) != 3 or parts[0] != TOKEN_PREFIX:
            raise InvalidReceiptError(
                "Malformed approval token: expected "
                f"'{TOKEN_PREFIX}{TOKEN_SEPARATOR}<ticket_id>{TOKEN_SEPARATOR}<signature>'"
            )

        ticket_id, signature = parts[1], parts[2]
        if not ticket_id or not signature:
            raise InvalidReceiptError("Malformed approval token: empty ticket id or signature")
        return ticket_id, signature

    def redeem_token(
        self,
        token: Any,
        expected_action: Optional[str] = None,
        expected_parameters: Optional[Dict[str, Any]] = None,
        expected_tenant_id: Optional[str] = None,
    ) -> ApprovalTicket:
        """
        Verify an approval token and consume its ticket, returning the ticket.

        The signature in the token is the *receipt* signature, so a valid token
        proves an authorized approver granted this specific ticket. Binding
        checks then prove the ticket authorizes *this* call and not a different
        one: an approval to open a fan must not actuate a feeder.
        """
        ticket_id, signature = self.parse_token(token)

        ticket = self.store.get(ticket_id)
        if ticket is None:
            raise InvalidTicketError(f"Referenced ticket '{ticket_id}' does not exist or has expired")

        if expected_action is not None and ticket.action != expected_action:
            raise InvalidReceiptError(
                f"Approval token is bound to action '{ticket.action}', not '{expected_action}'"
            )

        if expected_tenant_id is not None and ticket.tenant_id != expected_tenant_id:
            logger.warning(
                "[APPROVAL GATE][SECURITY] Cross-tenant token redemption refused: "
                "token tenant=%s caller tenant=%s",
                ticket.tenant_id, expected_tenant_id,
            )
            raise InvalidReceiptError("Approval token belongs to a different tenant")

        if expected_parameters is not None:
            approved = self._binding_view(ticket.parameters)
            requested = self._binding_view(expected_parameters)
            if approved != requested:
                logger.warning(
                    "[APPROVAL GATE][SECURITY] Parameter mismatch on ticket %s: "
                    "approved=%s requested=%s",
                    ticket_id, approved, requested,
                )
                raise InvalidReceiptError(
                    "Approval token was issued for different parameters than the "
                    "action now being attempted"
                )

        # Reconstruct the receipt from the token so the standard validation path
        # (integrity + expiry + atomic single-use) is the only way to consume.
        receipt = ApprovalReceipt(
            ticket_id=ticket_id,
            approver_user_id=ticket.approved_by or "",
            granted=True,
            timestamp=ticket.approved_at or 0.0,
            signature=signature,
        )
        return self.validate_and_consume(receipt)

    @staticmethod
    def _binding_view(params: Dict[str, Any]) -> Dict[str, Any]:
        """
        The subset of arguments an approval is bound to.

        `approval_token` itself is excluded: the redeemed call necessarily carries
        the token while the approved ticket did not, so comparing it would never
        match.
        """
        return {k: v for k, v in (params or {}).items() if k != "approval_token"}


# Global singleton gate instance
global_approval_gate = IoTApprovalGate()
