"""M5 print station: verify before print, seat shuffles, copies, PDFs with signed QR codes, scanner, receipts."""

import base64
import re
import time

import pytest
from fastapi.testclient import TestClient

from app.core import crypto
from app.core.db import SessionLocal
from app.core.errors import SecurityViolation
from app.core.models import LedgerLeaf, Question, Receipt, SealedPaper
from app.main import app
from app.modules.bank import service as bank
from app.modules.printing import pdf, qr, service
from tests.world import open_main_exam

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def world():
    open_main_exam([1, 2], [1])


def code_of(fn, *args) -> str:
    with pytest.raises(SecurityViolation) as exc:
        fn(*args)
    return exc.value.code.value


def test_verify_before_print():
    out = service.verify_before_print(1)
    assert out["questions_checked"] == 90 and out["manifest_ok"] and out["ledger_ok"] and out["esign_ok"]


def test_not_opened_is_too_early():
    assert code_of(service.verify_before_print, 2) == "TOO_EARLY"


def test_tampering_is_caught():
    with SessionLocal() as db:
        a, b = db.get(SealedPaper, 1), db.get(SealedPaper, 2)
        a.ciphertext, b.ciphertext = b.ciphertext, a.ciphertext
        db.commit()
    try:
        assert code_of(service.verify_before_print, 1) == "MANIFEST_MISMATCH"
    finally:
        with SessionLocal() as db:
            a, b = db.get(SealedPaper, 1), db.get(SealedPaper, 2)
            a.ciphertext, b.ciphertext = b.ciphertext, a.ciphertext
            db.commit()
    with SessionLocal() as db:
        leaf = db.query(LedgerLeaf).filter_by(centre_id=1).one()
        original = leaf.paper_id
        leaf.paper_id = "P0499" if original != "P0499" else "P0498"
        db.commit()
    try:
        assert code_of(service.verify_before_print, 1) == "LEDGER_MISMATCH"
    finally:
        with SessionLocal() as db:
            db.query(LedgerLeaf).filter_by(centre_id=1).one().paper_id = original
            db.commit()
    qid = service.seat_order(1, 1)[0]
    with SessionLocal() as db:
        row = db.get(Question, qid)
        text = row.text
        row.text = text + " (edited)"
        db.commit()
    try:
        assert code_of(service.verify_before_print, 1) == "BAD_SIGNATURE"
    finally:
        with SessionLocal() as db:
            db.get(Question, qid).text = text
            db.commit()
        bank.reload_bank()
    assert service.verify_before_print(1)["questions_checked"] == 90


def test_seat_orders():
    orders = [service.seat_order(1, s) for s in range(1, 31)]
    assert orders[6] == service.seat_order(1, 7)
    assert len({tuple(o) for o in orders}) == 30 and all(sorted(o) == sorted(orders[0]) for o in orders)
    assert all(sorted(item["option_order"]) == [0, 1, 2, 3] for item in service.seat_layout(1, 4))


def test_copies_idempotent():
    ids = service.make_copies(1, 30)
    assert ids[3] == "001-004" and len(ids) == 30
    assert service.make_copies(1, 30) == ids and len(service.list_copies(1)) == 30


def test_pdf_and_qr():
    data = service.render_pdf("001-004")
    pages = pdf.pages("001-004")
    assert data.startswith(b"%PDF") and len(pages) >= 8
    assert len(re.findall(rb"/Type\s*/Page[^s]", data)) == len(pages)
    assert len(re.findall(rb"/Subtype\s*/Image", data)) >= len(pages)
    assert all(len(qr.make_qr_payload(1, 4, p["page"], p["text"])) < 200 for p in pages)


def test_scanner():
    service.make_copies(1, 30)
    page = pdf.pages("001-005")[0]
    code = qr.make_qr_payload(1, 5, 1, page["text"])
    assert service.verify_qr(code, 5)["status"] == "GENUINE"
    flipped = code[:40] + ("A" if code[40] != "A" else "B") + code[41:]
    assert service.verify_qr(flipped)["status"] == "TAMPERED"
    assert service.verify_qr(qr.make_qr_payload(1, 99, 1, "invented"))["status"] == "UNKNOWN"
    other = qr.make_qr_payload(1, 6, 2, pdf.pages("001-006")[1]["text"])
    assert service.verify_qr(other, 6)["status"] == "GENUINE"
    dup = service.verify_qr(other, 7)
    assert dup["status"] == "DUPLICATE" and "seat 6" in dup["reason"]


def test_receipt():
    r = service.sign_receipt("printer-A", ["001-001", "001-002"])
    assert service.verify_receipt(r["receipt_id"]) is True
    with SessionLocal() as db:
        db.get(Receipt, r["receipt_id"]).copy_ids_json = '["001-001", "001-003"]'
        db.commit()
    assert service.verify_receipt(r["receipt_id"]) is False


def test_thirty_pdfs_fast():
    service.make_copies(1, 30)
    started = time.perf_counter()
    for seat in range(1, 31):
        assert service.render_pdf(f"001-{seat:03d}").startswith(b"%PDF")
    seconds = time.perf_counter() - started
    print(f"30 PDFs in {seconds:.1f} s")
    assert seconds < 15


def test_api():
    assert client.get("/api/print/1/verify").json()["questions_checked"] == 90
    assert client.get("/api/print/2/verify").json()["code"] == "TOO_EARLY"
    assert client.post("/api/print/1/copies", json={"seats": 30}).json()["copy_ids"][0] == "001-001"
    assert client.get("/api/print/1/copies").json()[0]["copy_id"] == "001-001"
    res = client.get("/api/print/copy/001-002.pdf")
    assert res.headers["content-type"] == "application/pdf" and res.content.startswith(b"%PDF")
    assert client.get("/api/print/copy/001-002/qr/1.png").content.startswith(b"\x89PNG")
    rec = client.post("/api/print/receipt", json={"printer_id": "printer-B", "copy_ids": ["001-002"]}).json()
    assert client.get(f"/api/print/receipt/{rec['receipt_id']}/verify").json() == {"valid": True}
    code = qr.make_qr_payload(1, 8, 1, pdf.pages("001-008")[0]["text"])
    assert client.post("/api/scan/verify", json={"qr": code, "scanned_at_seat": 8}).json()["status"] == "GENUINE"
    assert len(base64.urlsafe_b64decode(code + "==")) == 90 and crypto.sha256(b"")
