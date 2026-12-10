"""Offline release: the same signed 158-byte bundle as online centres, carried by an untrusted SMS gateway."""

from sqlalchemy import select

from app.core import audit, config, crypto, keystore
from app.core.db import SessionLocal
from app.core.models import Centre
from app.modules.offline import payload, sms_gateway
from app.modules.vault import registry, release_service
from app.modules.vault.centre_device import CentreDevice


def dispatch_sms(exam_id: str = config.EXAM_ID, centre_ids: list[int] | None = None) -> dict:
    """Build and send a fresh bundle to each centre (default: the exam's offline centres).
    INSUFFICIENT_APPROVALS and TOO_EARLY propagate unchanged (already audited)."""
    exam = registry.get_exam(exam_id)
    if centre_ids is None:
        with SessionLocal() as db:
            offline = set(db.scalars(select(Centre.id).where(Centre.online.is_(False))).all())
        centre_ids = [c for c in exam["centre_ids"] if c in offline]
    sizes = []
    for c in centre_ids:
        bundle = release_service.build_bundle(c, exam_id)
        sms_gateway.send(c, bundle)
        sizes.append(len(bundle))
    max_bytes = max(sizes, default=0)
    audit.log("offline", "dispatch", "ok", {"exam_id": exam_id, "sent": len(sizes), "max_bytes": max_bytes})
    return {"sent": len(sizes), "max_bytes": max_bytes,
            "segments_each": payload.describe(bytes(max_bytes))["segments"] if sizes else 0, "centre_ids": list(centre_ids)}


def open_from_sms(centre_id: int, message_id: int | None = None, payload_b64: str | None = None,
                  exam_id: str = config.EXAM_ID) -> dict:
    """Open with exactly the checks an online centre uses (CentreDevice.open_bundle); no shortcuts."""
    data = sms_gateway.get(message_id)["payload"] if message_id is not None else crypto.b64d(payload_b64 or "")
    paper = CentreDevice(centre_id, exam_id).open_bundle(data)
    ex = keystore.load("centre", centre_id)["exams"][exam_id]
    return {"paper_id": paper["paper_id"], "n_questions": len(paper["questions"]), "opened_at": ex["opened_at"],
            "paper": paper if config.DEMO_MODE else None}


def qr_png(message_id: int) -> bytes:
    """The raw bundle as a binary QR code: the fallback channel when SMS fails."""
    import io

    import qrcode

    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(sms_gateway.get(message_id)["payload"])
    qr.make(fit=True)
    buf = io.BytesIO()
    qr.make_image().save(buf, format="PNG")
    return buf.getvalue()
