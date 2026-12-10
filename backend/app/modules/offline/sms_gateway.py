"""A mock, UNTRUSTED SMS carrier. It only stores and forwards bytes; tamper() and replay() model an attacker
(Python functions for the attack console, no HTTP routes). The bundle's signature and counter make both useless."""

from sqlalchemy import select

from app.core import crypto
from app.core.db import SessionLocal
from app.core.models import SmsMessage, utcnow


def _out(m: SmsMessage) -> dict:
    return {"id": m.id, "centre_id": m.centre_id, "received_at": m.sent_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "bytes": m.bytes, "payload_b64": crypto.b64e(m.payload)}


def send(centre_id: int, payload: bytes) -> int:
    with SessionLocal() as db:
        m = SmsMessage(centre_id=centre_id, payload=payload, bytes=len(payload), sent_at=utcnow())
        db.add(m)
        db.commit()
        return m.id


def inbox(centre_id: int) -> list[dict]:
    with SessionLocal() as db:
        rows = db.scalars(select(SmsMessage).where(SmsMessage.centre_id == centre_id).order_by(SmsMessage.id.desc())).all()
    return [_out(m) for m in rows]


def get(message_id: int) -> dict:
    with SessionLocal() as db:
        m = db.get(SmsMessage, message_id)
    if m is None:
        raise KeyError(message_id)
    return {**_out(m), "payload": m.payload}


def tamper(message_id: int, byte_index: int, xor: int = 0x01) -> None:
    with SessionLocal() as db:
        m = db.get(SmsMessage, message_id)
        data = bytearray(m.payload)
        data[byte_index] ^= xor
        m.payload = bytes(data)
        db.commit()


def replay(message_id: int) -> int:
    m = get(message_id)
    return send(m["centre_id"], m["payload"])
