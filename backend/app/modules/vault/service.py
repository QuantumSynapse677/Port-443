"""Public vault functions other modules call."""

from datetime import timedelta

from sqlalchemy import func, select

from app.core import audit, config, crypto, keystore
from app.core.db import SessionLocal
from app.core.errors import SecurityViolation, ViolationCode
from app.core.models import Centre, SealedPaper, Trustee, utcnow
from app.modules.vault import centres, lock, registry, release_service, settings, shamir_util, timeclient
from app.modules.vault.provision import VaultConflict, provision  # noqa: F401  (re-exported)


def ensure_provisioned(minutes_from_now: int | None = None) -> dict:
    """Provision the main exam once (T = now + minutes). Other modules' tests call this."""
    try:
        exam = registry.get_exam(config.EXAM_ID)
        return {"exam_id": config.EXAM_ID, "T": exam["T"], "sealed": len(exam["centre_ids"]), "pk_T_b64": exam["pk_T_b64"]}
    except KeyError:
        minutes = settings.demo_default_minutes() if minutes_from_now is None else minutes_from_now
        return provision(lock.iso_z(utcnow() + timedelta(minutes=minutes)))


def release_status(exam_id: str = config.EXAM_ID) -> dict:
    exam = registry.get_exam(exam_id)
    now = timeclient.server_now()
    T = lock.parse_z(exam["T"])
    ids = release_service.approvals(exam_id)
    with SessionLocal() as db:
        status = dict(db.execute(select(Centre.status, func.count()).group_by(Centre.status)).all())
        online = db.scalar(select(func.count()).select_from(Centre).where(Centre.online.is_(True)))
        offline = db.scalar(select(func.count()).select_from(Centre).where(Centre.online.is_(False)))
        sealed = db.scalar(select(func.count()).select_from(SealedPaper))
    main = exam_id == config.EXAM_ID
    return {"exam_id": exam_id, "T": exam["T"], "now": lock.iso_z(now), "seconds_to_T": round((T - now).total_seconds()),
            "approvals": len(ids), "threshold": config.TRUSTEE_THRESHOLD, "approved_trustees": ids,
            "time_key_available": now >= T, "sealed": sealed if main else len(exam["centre_ids"]),
            "released": status.get("released", 0) if main else 0, "opened": status.get("opened", 0) if main else 0,
            "online_total": online, "offline_total": offline}


def verify_manifest(centre_id: int) -> None:
    """The sealed ciphertext must carry a valid system manifest signature, else MANIFEST_MISMATCH."""
    with SessionLocal() as db:
        row = db.get(SealedPaper, centre_id)
    if row is None:
        raise KeyError(centre_id)
    msg = lock.manifest_message(row.nonce, row.ciphertext, config.EXAM_ID, centre_id, row.paper_id)
    if not crypto.verify(centres.system_keypair("manifest")["pub"], msg, row.manifest_sig):
        exc = SecurityViolation(ViolationCode.MANIFEST_MISMATCH, "Sealed paper does not match its signed manifest.",
                                {"centre_id": centre_id})
        audit.record_violation("vault", f"manifest c{centre_id}", exc)
        raise exc


def forensic_key(centre_id: int, exam_id: str = config.EXAM_ID) -> bytes:
    """K_c for a post-exam investigation: needs sk_T (TOO_EARLY before T), 3 trustees' shares and the escrowed D_c."""
    exam = registry.get_exam(exam_id)
    if centre_id not in exam["centre_ids"]:
        raise KeyError(f"centre {centre_id} is not provisioned for {exam_id}")  # its keystore entry may be stale
    sk_t = timeclient.fetch_secret(exam_id, exam["T"])
    store = keystore.load("centre", centre_id)
    ex, d_c = store["exams"][exam_id], store["device"]["d"]
    tk_c = crypto.aead_decrypt(lock.time_key(crypto.x25519_shared(sk_t, ex["eph_pub"]), exam_id, centre_id),
                               ex["time_nonce"], ex["time_ct"], f"time|{exam_id}|{centre_id}")
    shares = [(j, shamir_util.xor(keystore.load("trustee", j)["exams"][exam_id]["wrapped"][str(centre_id)],
                                  shamir_util.wrap_pad(d_c, exam_id, centre_id, j))) for j in (1, 2, 3)]
    k_c = lock.paper_key(shamir_util.combine(shares), tk_c, d_c, exam_id, centre_id)
    audit.log("vault", "forensic_key", "ok", {"centre": centre_id, "exam_id": exam_id})
    return k_c


def seat_key(centre_id: int) -> bytes:
    ex = keystore.load("centre", centre_id)["exams"].get(config.EXAM_ID, {})
    return crypto.hkdf(ex["k_c"] if "k_c" in ex else forensic_key(centre_id), "seat-shuffle")


def list_trustees(exam_id: str = config.EXAM_ID) -> list[dict]:
    centres.ensure_trustees()
    approved = set(release_service.approvals(exam_id))
    with SessionLocal() as db:
        rows = db.scalars(select(Trustee).order_by(Trustee.id)).all()
    return [{"id": t.id, "name": t.name, "pub_b64": crypto.b64e(t.pub), "approved": t.id in approved} for t in rows]


def dashboard_centres() -> list[dict]:
    with SessionLocal() as db:
        rows = db.scalars(select(Centre).order_by(Centre.id)).all()
    return [{"id": c.id, "name": c.name, "lat": c.lat, "lon": c.lon, "online": c.online, "status": c.status} for c in rows]
