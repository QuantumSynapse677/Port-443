"""The one error type for every blocked action (CLAUDE.md section 8).

Raise SecurityViolation from any security check. The API handler in main.py turns
it into HTTP 403 {"blocked": true, "code", "reason", "detail"} and audits it.

If your code calls core.audit.record_violation() itself before raising (useful
when it is called directly, not over HTTP, e.g. by the attack console), the
handler sees exc.audit_seq is already set and does not log it twice.
"""

from enum import Enum
from typing import Any


class ViolationCode(str, Enum):
    BAD_SIGNATURE = "BAD_SIGNATURE"
    UNSIGNED_CONTENT = "UNSIGNED_CONTENT"
    CERT_EXPIRED = "CERT_EXPIRED"
    BAD_OTP = "BAD_OTP"
    TOO_EARLY = "TOO_EARLY"
    INSUFFICIENT_APPROVALS = "INSUFFICIENT_APPROVALS"
    NONCE_REUSED = "NONCE_REUSED"
    STALE_APPROVAL = "STALE_APPROVAL"
    UNKNOWN_TRUSTEE = "UNKNOWN_TRUSTEE"
    BAD_CREDENTIAL = "BAD_CREDENTIAL"
    REPLAY = "REPLAY"
    WRONG_TARGET = "WRONG_TARGET"
    PAYLOAD_TOO_LARGE = "PAYLOAD_TOO_LARGE"
    DECRYPT_FAILED = "DECRYPT_FAILED"
    LEDGER_MISMATCH = "LEDGER_MISMATCH"
    MANIFEST_MISMATCH = "MANIFEST_MISMATCH"
    UNKNOWN_COPY = "UNKNOWN_COPY"
    DUPLICATE_COPY = "DUPLICATE_COPY"


class SecurityViolation(Exception):
    """A security check refused an action."""

    def __init__(self, code: ViolationCode | str, reason: str, detail: dict[str, Any] | None = None):
        self.code = ViolationCode(code)  # raises ValueError on an unknown code
        self.reason = reason
        self.detail = detail or {}
        self.audit_seq: int | None = None
        super().__init__(f"{self.code.value}: {reason}")

    def to_response(self) -> dict[str, Any]:
        """The exact blocked shape from CLAUDE.md section 9."""
        return {"blocked": True, "code": self.code.value, "reason": self.reason, "detail": self.detail}
