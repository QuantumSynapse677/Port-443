"""Hash-chained audit log (CLAUDE.md section 8).

Each entry's hash = sha256(prev_hash || canonical_json(entry)), where entry holds
seq, ts, actor, action, outcome and detail. Editing, deleting or reordering any row
breaks the chain, and verify_chain() reports it.

The log writes in its own session and commits at once, so a blocked action is still
recorded even when the request that caused it rolls back.
Never put secrets, keys, shares or OTPs in `detail`.
"""

import json
import threading
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select

from app.core.crypto import canonical_json, sha256
from app.core.db import SessionLocal
from app.core.errors import SecurityViolation
from app.core.models import AuditLog

GENESIS_HASH = "0" * 64
_lock = threading.Lock()


def _entry_hash(prev_hash: str, entry: dict[str, Any]) -> str:
    return sha256(bytes.fromhex(prev_hash) + canonical_json(entry)).hex()


def _row_entry(row: AuditLog) -> dict[str, Any]:
    return {
        "seq": row.seq, "ts": row.ts, "actor": row.actor, "action": row.action,
        "outcome": row.outcome, "detail": json.loads(row.detail_json),
    }


def log(actor: str, action: str, outcome: str, detail: dict[str, Any] | None = None) -> int:
    """Append one entry and return its seq. outcome is "ok" or "blocked"."""
    if outcome not in {"ok", "blocked"}:
        raise ValueError("outcome must be 'ok' or 'blocked'")
    detail = detail or {}
    with _lock, SessionLocal() as db:
        last = db.execute(select(AuditLog).order_by(AuditLog.seq.desc()).limit(1)).scalar_one_or_none()
        seq = (last.seq + 1) if last else 1
        prev_hash = last.hash if last else GENESIS_HASH
        ts = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        entry = {"seq": seq, "ts": ts, "actor": actor, "action": action, "outcome": outcome, "detail": detail}
        row = AuditLog(
            seq=seq, ts=ts, actor=actor, action=action, outcome=outcome,
            detail_json=canonical_json(detail).decode("utf-8"),
            prev_hash=prev_hash, hash=_entry_hash(prev_hash, entry),
        )
        db.add(row)
        db.commit()
        return seq


def record_violation(actor: str, action: str, exc: SecurityViolation) -> int:
    """Audit a SecurityViolation once. Call before raising when code runs outside HTTP."""
    if exc.audit_seq is None:
        exc.audit_seq = log(actor, action, "blocked", {
            "code": exc.code.value, "reason": exc.reason, "detail": exc.detail,
        })
    return exc.audit_seq


def recent(limit: int = 50) -> list[dict[str, Any]]:
    """Newest first, in the API shape: seq, ts, actor, action, outcome, detail, hash."""
    limit = max(1, min(limit, 500))
    with SessionLocal() as db:
        rows = db.execute(select(AuditLog).order_by(AuditLog.seq.desc()).limit(limit)).scalars().all()
        return [{**_row_entry(r), "hash": r.hash} for r in rows]


def verify_chain() -> bool:
    """Recompute every hash from the start. False if any row was edited, removed or reordered."""
    return chain_status()["valid"]


def chain_status() -> dict[str, Any]:
    with SessionLocal() as db:
        rows = db.execute(select(AuditLog).order_by(AuditLog.seq)).scalars().all()
    prev = GENESIS_HASH
    for expected_seq, row in enumerate(rows, start=1):
        if row.seq != expected_seq or row.prev_hash != prev or row.hash != _entry_hash(prev, _row_entry(row)):
            return {"valid": False, "entries": len(rows), "first_bad_seq": row.seq}
        prev = row.hash
    return {"valid": True, "entries": len(rows)}
