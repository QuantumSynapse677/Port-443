"""Mock Aadhaar eSign Service Provider (ESP).

Flow, as in India's eSign: the setter proves identity with an OTP, the ESP issues a short-lived
certificate for a fresh key pair, the document hash is signed, and the private key is thrown away.
Nothing secret is kept: OTPs exist only as hashes in memory, signing keys only inside one call.
The only stored private key is the ESP's own issuer key (keystore system/esp).
"""

import hmac
import json
import secrets
import threading
from datetime import datetime, timedelta, timezone

from app.core import audit, config, crypto, keystore
from app.core.db import SessionLocal
from app.core.errors import SecurityViolation, ViolationCode
from app.core.models import EsignCert, Question, Setter, utcnow

ISSUER = "MOCK-ESP"
MAX_OTP_ATTEMPTS = 3
_TXNS: dict[str, dict] = {}  # txn_id -> {setter_id, otp_hash, expires_at, attempts, used}
_lock = threading.Lock()


def _now() -> datetime:
    return utcnow()


def iso(dt: datetime) -> str:
    """Naive UTC datetime -> ISO 8601 string with microseconds and a Z; the exact form that gets signed."""
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def parse_iso(text: str) -> datetime:
    dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def _fail(actor: str, action: str, code: ViolationCode, reason: str, detail: dict | None = None):
    exc = SecurityViolation(code, reason, detail)
    audit.record_violation(actor, action, exc)
    raise exc


def _esp_keys() -> dict:
    with _lock:
        if not keystore.exists("system", "esp"):
            priv, pub = crypto.new_ed25519()
            keystore.save("system", "esp", {"priv": priv, "pub": pub})
    return keystore.load("system", "esp")


def content_hash(q: dict) -> str:
    """sha256 over the signed fields, including the setter id, as hex."""
    fields = {k: q.get(k) for k in ("setter_id", "topic", "text", "options", "answer_index", "difficulty_b", "template")}
    return crypto.sha256(crypto.canonical_json(fields)).hex()


# --- OTP transactions ----------------------------------------------------------

def _open_txn(setter_id: str) -> tuple[str, str, datetime]:
    """Create an OTP transaction for a known setter; returns (txn_id, otp, expires_at). The OTP itself is not kept."""
    with SessionLocal() as db:
        if db.get(Setter, setter_id) is None:
            _fail("esign", f"otp {setter_id}", ViolationCode.BAD_CREDENTIAL, "Unknown setter.", {"setter_id": setter_id})
    txn_id, otp = secrets.token_hex(16), f"{secrets.randbelow(10**6):06d}"
    expires = _now() + timedelta(seconds=config.OTP_TTL_SECONDS)
    with _lock:
        stale = [t for t, v in _TXNS.items() if v["expires_at"] < _now() - timedelta(seconds=config.OTP_TTL_SECONDS)]
        for t in stale:
            del _TXNS[t]
        _TXNS[txn_id] = {"setter_id": setter_id, "otp_hash": crypto.sha256(f"{txn_id}|{otp}").hex(),
                         "expires_at": expires, "attempts": 0, "used": False}
    return txn_id, otp, expires


def request_otp(setter_id: str) -> dict:
    """Start an eSign transaction. The OTP is returned only in DEMO_MODE (in real eSign it goes by SMS)."""
    txn_id, otp, expires = _open_txn(setter_id)
    return {"txn_id": txn_id, "expires_at": iso(expires), "demo_otp": otp if config.DEMO_MODE else None}


def _consume(txn_id: str, otp: str) -> str:
    """Check the OTP in the required order and mark the transaction used; returns the setter id."""
    action = f"sign txn {str(txn_id)[:8]}"
    with _lock:
        t = _TXNS.get(txn_id)
        if t is None or t["used"]:
            _fail("esign", action, ViolationCode.BAD_OTP, "Unknown or already used eSign transaction.")
        if _now() > t["expires_at"]:
            _fail("esign", action, ViolationCode.BAD_OTP, "OTP expired.")
        if t["attempts"] >= MAX_OTP_ATTEMPTS:
            _fail("esign", action, ViolationCode.BAD_OTP, "Transaction locked after 3 wrong OTPs.")
        if not hmac.compare_digest(t["otp_hash"], crypto.sha256(f"{txn_id}|{otp}").hex()):
            t["attempts"] += 1
            _fail("esign", action, ViolationCode.BAD_OTP, "Wrong OTP.", {"attempts": t["attempts"]})
        t["used"] = True
        return t["setter_id"]


# --- certificates and signing ----------------------------------------------------

def _cert_body(cert_id: str, setter_id: str, pub: bytes, issued_at: datetime, expires_at: datetime) -> dict:
    return {"cert_id": cert_id, "setter_id": setter_id, "pub_b64": crypto.b64e(pub),
            "issued_at": iso(issued_at), "expires_at": iso(expires_at), "issuer": ISSUER}


def _issue_cert(setter_id: str, pub: bytes, issued_at: datetime, expires_at: datetime) -> dict:
    """The ESP signs a certificate body for `pub` and stores it (public data only)."""
    body = _cert_body(secrets.token_hex(16), setter_id, pub, issued_at, expires_at)
    issuer_sig = crypto.sign(_esp_keys()["priv"], crypto.canonical_json(body))
    with SessionLocal() as db:
        db.add(EsignCert(id=body["cert_id"], setter_id=setter_id, pub=pub, issued_at=issued_at,
                         expires_at=expires_at, issuer_sig=issuer_sig))
        db.commit()
    return {**body, "issuer_sig_b64": crypto.b64e(issuer_sig)}


def _sign_docs(setter_id: str, doc_hashes: list[str]) -> tuple[dict, list[dict]]:
    priv, pub = crypto.new_ed25519()
    issued = _now()
    cert = _issue_cert(setter_id, pub, issued, issued + timedelta(seconds=config.CERT_TTL_SECONDS))
    signed_at = iso(_now())
    sigs = [{"doc_hash": h, "signed_at": signed_at, "signature_b64": crypto.b64e(crypto.sign(
        priv, crypto.canonical_json({"doc_hash": h, "signed_at": signed_at, "cert_id": cert["cert_id"]})))}
        for h in doc_hashes]
    del priv  # the signing key is never written anywhere
    audit.log("esign", "sign", "ok", {"setter_id": setter_id, "cert_id": cert["cert_id"], "documents": len(doc_hashes)})
    return cert, sigs


def sign_with_otp(txn_id: str, otp: str, doc_hash: str) -> dict:
    cert, [sig] = _sign_docs(_consume(txn_id, otp), [doc_hash])
    return {"signature_b64": sig["signature_b64"], "signed_at": sig["signed_at"], "cert": cert}


def sign_batch_with_otp(txn_id: str, otp: str, doc_hashes: list[str]) -> dict:
    cert, sigs = _sign_docs(_consume(txn_id, otp), list(doc_hashes))
    return {"signatures": sigs, "cert": cert}


def get_cert(cert_id: str) -> dict | None:
    with SessionLocal() as db:
        row = db.get(EsignCert, cert_id)
        if row is None:
            return None
        body = _cert_body(row.id, row.setter_id, row.pub, row.issued_at, row.expires_at)
        return {**body, "issuer_sig_b64": crypto.b64e(row.issuer_sig)}


# --- verification ----------------------------------------------------------------

def _fields(q) -> dict:
    """The signed fields plus signature data, from a Question row or a bank dict."""
    if isinstance(q, Question):
        return {"id": q.id, "setter_id": q.setter_id, "topic": q.topic, "text": q.text,
                "options": json.loads(q.options_json), "answer_index": q.answer_index,
                "difficulty_b": q.difficulty_b, "template": json.loads(q.template_json) if q.template_json else None,
                "content_hash": q.content_hash.hex() if q.content_hash else None, "signature": q.signature,
                "cert_id": q.cert_id, "signed_at": iso(q.signed_at) if q.signed_at else None}
    signed_at = q.get("signed_at")
    sig = q.get("signature_b64")
    return {**q, "id": q.get("id"), "signature": crypto.b64d(sig) if sig else None, "cert_id": q.get("cert_id"),
            "signed_at": iso(signed_at) if isinstance(signed_at, datetime) else signed_at,
            "content_hash": q.get("content_hash")}


def _trusted_cert(cert_id: str, cache: dict, fail) -> dict:
    """Load a certificate and check that the ESP issued it; cached per batch."""
    if cert_id in cache:
        return cache[cert_id]
    with SessionLocal() as db:
        row = db.get(EsignCert, cert_id)
    if row is None:
        fail(ViolationCode.BAD_SIGNATURE, "Certificate not found.")
    body = _cert_body(row.id, row.setter_id, row.pub, row.issued_at, row.expires_at)
    if not crypto.verify(_esp_keys()["pub"], crypto.canonical_json(body), row.issuer_sig):
        fail(ViolationCode.BAD_SIGNATURE, "Certificate was not issued by the eSign service provider.")
    cache[cert_id] = {"setter_id": row.setter_id, "pub": row.pub, "issued_at": row.issued_at, "expires_at": row.expires_at}
    return cache[cert_id]


def verify_question_signature(q, cert_cache: dict | None = None) -> None:
    """Raise SecurityViolation unless q carries a valid eSign of its current content by its own setter."""
    f = _fields(q)
    qid = f["id"] or "submission"

    def fail(code: ViolationCode, reason: str):
        _fail("esign-verifier", f"verify {qid}", code, reason, {"question_id": qid})

    if not f["signature"] or not f["cert_id"] or not f["signed_at"]:
        fail(ViolationCode.UNSIGNED_CONTENT, "Question has no eSign signature.")
    cert = _trusted_cert(f["cert_id"], {} if cert_cache is None else cert_cache, fail)
    if cert["setter_id"] != f["setter_id"]:
        fail(ViolationCode.BAD_SIGNATURE, "Question was signed by a different setter.")
    recomputed = content_hash(f)
    msg = crypto.canonical_json({"doc_hash": recomputed, "signed_at": f["signed_at"], "cert_id": f["cert_id"]})
    if recomputed != f["content_hash"] or not crypto.verify(cert["pub"], msg, f["signature"]):
        fail(ViolationCode.BAD_SIGNATURE, "Question content changed after it was signed.")
    if not cert["issued_at"] <= parse_iso(f["signed_at"]) <= cert["expires_at"]:
        fail(ViolationCode.CERT_EXPIRED, "Signature time is outside the certificate's validity window.")
