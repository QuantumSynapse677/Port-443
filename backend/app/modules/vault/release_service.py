"""Trustee approvals, centre challenges and the signed 158-byte release bundle."""

import threading
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core import audit, config, crypto, keystore
from app.core.db import SessionLocal
from app.core.errors import SecurityViolation, ViolationCode
from app.core.models import Approval, Centre, ReleaseCounter, Trustee, utcnow
from app.modules.offline import payload
from app.modules.vault import centres, lock, registry, settings, timeclient
from app.modules.vault.provision import VaultConflict

_lock = threading.Lock()
_challenges: dict[bytes, dict] = {}


def _fail(action: str, code: ViolationCode, reason: str, detail: dict | None = None):
    exc = SecurityViolation(code, reason, detail)
    audit.record_violation("release-service", action, exc)
    raise exc


def approvals(exam_id: str) -> list[int]:
    """Distinct accepted trustee ids, in order of first approval."""
    with SessionLocal() as db:
        rows = db.scalars(select(Approval.trustee_id).where(Approval.exam_id == exam_id, Approval.accepted.is_(True))
                          .order_by(Approval.id)).all()
    return list(dict.fromkeys(rows))


def _check_approval(payload_: dict, signature: bytes, shares: dict | None, action: str) -> dict:
    j = payload_.get("trustee_id")
    with SessionLocal() as db:
        trustee = db.get(Trustee, j) if isinstance(j, int) else None
    if trustee is None:
        _fail(action, ViolationCode.UNKNOWN_TRUSTEE, "No such trustee.", {"trustee_id": j})
    if not crypto.verify(trustee.pub, crypto.canonical_json(payload_), signature):
        _fail(action, ViolationCode.BAD_SIGNATURE, "Approval signature is not valid for this trustee.")
    try:
        exam = registry.get_exam(payload_.get("exam_id"))
        issued = lock.parse_z(payload_["issued_at"])
    except (KeyError, TypeError, ValueError):
        _fail(action, ViolationCode.STALE_APPROVAL, "Approval is for an exam that is not registered.")
    if payload_.get("T") != exam["T"] or payload_.get("action") != "RELEASE":
        _fail(action, ViolationCode.STALE_APPROVAL, "Approval is for a different exam time.", {"T": payload_.get("T")})
    age = (utcnow() - issued).total_seconds()
    if age > config.APPROVAL_MAX_AGE_SECONDS or age < -60:
        _fail(action, ViolationCode.STALE_APPROVAL, "Approval is too old or dated in the future.", {"age_seconds": round(age)})
    with SessionLocal() as db:
        if db.scalar(select(Approval.id).where(Approval.trustee_id == j, Approval.nonce == payload_.get("nonce"))):
            _fail(action, ViolationCode.NONCE_REUSED, "This approval nonce was already used.")
    if shares is None or crypto.sha256(crypto.canonical_json(shares)).hex() != payload_.get("shares_digest"):
        _fail(action, ViolationCode.BAD_SIGNATURE, "Shares do not match the signed digest.")
    return exam


def submit_approval(payload_: dict, signature: bytes, shares: dict | None = None) -> dict:
    """Checks in order: trustee, signature, exam and T, age, nonce, shares digest. Then stores it."""
    j = payload_.get("trustee_id")
    action = f"approve T{j}"
    _check_approval(payload_, signature, shares, action)
    exam_id = payload_["exam_id"]
    try:
        with SessionLocal() as db:
            db.add(Approval(exam_id=exam_id, trustee_id=j, nonce=payload_["nonce"], issued_at=lock.parse_z(payload_["issued_at"]),
                            payload=crypto.canonical_json(payload_).decode(), signature=signature, accepted=True))
            db.commit()
    except IntegrityError:
        _fail(action, ViolationCode.NONCE_REUSED, "This approval nonce was already used.")
    with _lock:
        name = f"pool_{exam_id}"
        pool = keystore.load("system", name) if keystore.exists("system", name) else {}
        pool[str(j)] = {c: crypto.b64d(w) for c, w in shares.items()}
        keystore.save("system", name, pool)
    audit.log("release-service", "approve", "ok", {"exam_id": exam_id, "trustee": j})
    return {"accepted": True, "approvals": len(approvals(exam_id))}


def _next_counter(exam_id: str, c: int) -> int:
    with _lock:
        if exam_id == config.EXAM_ID:
            with SessionLocal() as db:
                row = db.get(ReleaseCounter, c) or ReleaseCounter(centre_id=c, last_counter=0)
                row.last_counter += 1
                db.merge(row)
                db.commit()
                return row.last_counter
        name = f"counters_{exam_id}"
        counters = keystore.load("system", name) if keystore.exists("system", name) else {}
        counters[str(c)] = counters.get(str(c), 0) + 1
        keystore.save("system", name, counters)
        return counters[str(c)]


def build_bundle(centre_id: int, exam_id: str = config.EXAM_ID) -> bytes:
    """Needs 3 distinct approvals and the time server's key (only at or after T)."""
    try:
        exam = registry.get_exam(exam_id)
    except KeyError as exc:
        raise VaultConflict("This exam has not been provisioned.") from exc
    if centre_id not in exam["centre_ids"]:
        raise VaultConflict(f"Centre {centre_id} is not provisioned for this exam.")
    ids = approvals(exam_id)
    if len(ids) < config.TRUSTEE_THRESHOLD:
        _fail(f"bundle c{centre_id}", ViolationCode.INSUFFICIENT_APPROVALS, "Fewer than 3 trustees have approved.",
              {"approvals": len(ids), "threshold": config.TRUSTEE_THRESHOLD})
    sk_t = timeclient.fetch_secret(exam_id, exam["T"])
    pool = keystore.load("system", f"pool_{exam_id}")
    shares = [(j, pool[str(j)][str(centre_id)]) for j in ids[:config.TRUSTEE_THRESHOLD]]
    counter = _next_counter(exam_id, centre_id)
    bundle = payload.encode({"exam_no": payload.exam_no(exam_id), "centre_id": centre_id, "counter": counter,
                             "shares": shares, "sk_t": sk_t}, centres.system_keypair("release")["priv"])
    if exam_id == config.EXAM_ID:
        with SessionLocal() as db:
            centre = db.get(Centre, centre_id)
            if centre.status != "opened":
                centre.status = "released"
            db.commit()
    audit.log("release-service", "bundle", "ok", {"centre": centre_id, "exam_id": exam_id, "counter": counter, "bytes": len(bundle)})
    return bundle


def issue_challenge(c: int, exam_id: str = config.EXAM_ID) -> tuple[bytes, str]:
    nonce, expires = crypto.rand_bytes(32), utcnow() + timedelta(seconds=settings.challenge_ttl_seconds())
    with _lock:
        _challenges[nonce] = {"centre": c, "exam_id": exam_id, "expires": expires, "used": False}
    return nonce, lock.iso_z(expires)


def check_challenge(c: int, nonce: bytes, signature: bytes, exam_id: str = config.EXAM_ID) -> None:
    """Single use, short-lived, and signed by this centre's device key, else BAD_CREDENTIAL."""
    with _lock:
        ch = _challenges.get(nonce)
        fresh = ch and not ch["used"] and ch["centre"] == c and ch["exam_id"] == exam_id and utcnow() <= ch["expires"]
        if ch:
            ch["used"] = True
    if not fresh:
        _fail(f"challenge c{c}", ViolationCode.BAD_CREDENTIAL, "Unknown, expired or reused challenge.")
    with SessionLocal() as db:
        centre = db.get(Centre, c)
    if centre is None or not crypto.verify(centre.device_pub, lock.challenge_message(exam_id, c, nonce), signature):
        _fail(f"challenge c{c}", ViolationCode.BAD_CREDENTIAL, "Challenge answer is not signed by this centre's device.")
