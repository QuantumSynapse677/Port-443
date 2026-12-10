"""Printer receipts: the printer device signs which copies it printed, for which centre and when."""

import json

from sqlalchemy import select

from app.core import crypto, keystore
from app.core.db import SessionLocal
from app.core.models import Receipt, utcnow
from app.modules.printing import shuffle


def _keys(printer_id: str) -> dict:
    if not keystore.exists("printer", printer_id):  # ValueError for unsafe ids
        priv, pub = crypto.new_ed25519()
        keystore.save("printer", printer_id, {"priv": priv, "pub": pub})
    return keystore.load("printer", printer_id)


def _body(printer_id: str, copy_ids: list[str], printed_at: str) -> bytes:
    centres = {shuffle.parse_copy_id(c)[0] for c in copy_ids}
    if len(centres) != 1:
        raise ValueError("A receipt covers copies of exactly one centre.")
    return crypto.canonical_json({"printer_id": printer_id, "centre_id": centres.pop(), "copy_ids": copy_ids, "printed_at": printed_at})


def sign_receipt(printer_id: str, copy_ids: list[str]) -> dict:
    keys = _keys(printer_id)
    now = utcnow().replace(microsecond=0)
    printed_at = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    sig = crypto.sign(keys["priv"], _body(printer_id, list(copy_ids), printed_at))
    with SessionLocal() as db:
        row = Receipt(printer_id=printer_id, copy_ids_json=json.dumps(list(copy_ids)), signature=sig, created_at=now)
        db.add(row)
        db.commit()
        rid = row.id
    return {"receipt_id": rid, "signature_b64": crypto.b64e(sig), "printed_at": printed_at, "printer_pub_b64": crypto.b64e(keys["pub"])}


def verify_receipt(receipt_id: int) -> bool:
    with SessionLocal() as db:
        row = db.get(Receipt, receipt_id)
    if row is None:
        return False
    try:
        body = _body(row.printer_id, json.loads(row.copy_ids_json), row.created_at.strftime("%Y-%m-%dT%H:%M:%SZ"))
    except (ValueError, KeyError):
        return False
    return crypto.verify(_keys(row.printer_id)["pub"], body, row.signature)


def list_receipts() -> list[int]:
    with SessionLocal() as db:
        return list(db.scalars(select(Receipt.id)).all())
