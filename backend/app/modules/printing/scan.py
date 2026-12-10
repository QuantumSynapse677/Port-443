"""Invigilator scanner: GENUINE, TAMPERED, UNKNOWN or DUPLICATE. Never raises, but audits every violation."""

import threading

from app.core import audit, config, crypto
from app.core.db import SessionLocal
from app.core.errors import SecurityViolation, ViolationCode
from app.core.models import Centre, Copy
from app.modules.offline.payload import exam_no
from app.modules.printing import qr, shuffle

_register: dict[tuple[str, int], int | None] = {}
_lock = threading.Lock()


def _record(code: ViolationCode, reason: str, detail: dict) -> None:
    audit.record_violation("scanner", "verify_qr", SecurityViolation(code, reason, detail))


def verify_qr(code: str, scanned_at_seat: int | None = None) -> dict:
    out = {"status": "TAMPERED", "copy_id": None, "centre_id": None, "seat_no": None, "page": None, "reason": ""}
    try:
        f = qr.parse_qr(code)
        with SessionLocal() as db:
            centre = db.get(Centre, f["centre_id"])
        signed = centre is not None and f["exam_no"] == exam_no(config.EXAM_ID) and crypto.verify(centre.device_pub, f["body"], f["signature"])
    except (ValueError, TypeError):
        f, signed = None, False
    if not signed:
        out["reason"] = "The code is not a valid page signature from a centre device."
        _record(ViolationCode.BAD_SIGNATURE, out["reason"], {})
        return out
    cid = shuffle.copy_id(f["centre_id"], f["seat_no"])
    out.update(copy_id=cid, centre_id=f["centre_id"], seat_no=f["seat_no"], page=f["page"])
    with SessionLocal() as db:
        issued = db.get(Copy, cid) is not None
    if not issued:
        out.update(status="UNKNOWN", reason="This copy was never issued by the print station.")
        _record(ViolationCode.UNKNOWN_COPY, out["reason"], {"copy_id": cid})
        return out
    with _lock:
        key = (cid, f["page"])
        wrong_seat = scanned_at_seat is not None and scanned_at_seat != f["seat_no"]
        seen_elsewhere = key in _register and _register[key] != scanned_at_seat
        if not wrong_seat and not seen_elsewhere:
            _register[key] = scanned_at_seat
    if wrong_seat or seen_elsewhere:
        out.update(status="DUPLICATE", reason=f"This page belongs to seat {f['seat_no']} (copy {cid}).")
        _record(ViolationCode.DUPLICATE_COPY, out["reason"], {"copy_id": cid, "page": f["page"], "scanned_at_seat": scanned_at_seat})
        return out
    out.update(status="GENUINE", reason="Signed by the centre device for this seat and page.")
    return out
