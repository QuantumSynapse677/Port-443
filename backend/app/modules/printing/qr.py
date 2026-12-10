"""Signed page QR: version u8 | exam_no u32 | centre u16 | seat u16 | page u8 | page_hash 16 | Ed25519 signature 64
(90 bytes, 120 base64url characters). The centre device signs it, because the device prints."""

import base64
import struct

from app.core import config, crypto, keystore
from app.modules.offline.payload import exam_no

BODY = struct.Struct(">BIHHB16s")  # 26 bytes
PAYLOAD_LEN = BODY.size + 64  # 90


def make_qr_payload(centre_id: int, seat_no: int, page: int, page_text: str) -> str:
    body = BODY.pack(1, exam_no(config.EXAM_ID), centre_id, seat_no, page, crypto.sha256(page_text)[:16])
    sig = crypto.sign(keystore.load("centre", centre_id)["device"]["dev_priv"], body)
    text = base64.urlsafe_b64encode(body + sig).rstrip(b"=").decode()
    assert len(text) < 200
    return text


def parse_qr(text: str) -> dict:
    """Raises ValueError for anything that is not a well-formed 90-byte payload."""
    raw = base64.urlsafe_b64decode(text.strip() + "=" * (-len(text.strip()) % 4))
    if len(raw) != PAYLOAD_LEN or raw[0] != 1:
        raise ValueError("not a Ghost Paper page code")
    version, exam, centre, seat, page, page_hash = BODY.unpack_from(raw)
    return {"version": version, "exam_no": exam, "centre_id": centre, "seat_no": seat, "page": page,
            "page_hash": page_hash, "body": raw[:BODY.size], "signature": raw[BODY.size:]}


def qr_png_bytes(payload: str) -> bytes:
    import io

    import qrcode

    buf = io.BytesIO()
    qrcode.make(payload, error_correction=qrcode.constants.ERROR_CORRECT_M).save(buf, format="PNG")
    return buf.getvalue()
