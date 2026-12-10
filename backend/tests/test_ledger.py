"""M4 assignment ledger: salted, signed Merkle commitment with trustee copies of the root."""

import math

import pytest
from fastapi.testclient import TestClient

from app.core import crypto
from app.core.db import SessionLocal
from app.core.errors import SecurityViolation
from app.core.models import Ledger, LedgerLeaf
from app.main import app
from app.modules.bank import service as bank
from app.modules.ledger import service as ledger
from app.modules.papers import service as papers
from app.modules.vault import centres

client = TestClient(app)
EXAM = "VTX14-EXAM-01"


@pytest.fixture(scope="module", autouse=True)
def committed():
    bank.ensure_seeded(7)
    papers.ensure_generated(bytes(32))
    ledger.ensure_committed()


def code_of(fn, *args) -> str:
    with pytest.raises(SecurityViolation) as exc:
        fn(*args)
    return exc.value.code.value


def _leaf(c: int):
    with SessionLocal() as db:
        return db.query(LedgerLeaf).filter_by(exam_id=EXAM, centre_id=c).one()


def _set_leaf(c: int, **changes) -> dict:
    with SessionLocal() as db:
        row = db.query(LedgerLeaf).filter_by(exam_id=EXAM, centre_id=c).one()
        old = {k: getattr(row, k) for k in changes}
        for k, v in changes.items():
            setattr(row, k, v)
        db.commit()
    return old


def test_proofs_verify_for_all_centres():
    lengths = set()
    for c in range(1, 501):
        p = ledger.proof(c)
        assert ledger.verify(p) is True
        lengths.add(len(p["proof"]))
    assert max(lengths) <= math.ceil(math.log2(500))


def test_changed_paper_id_is_detected():
    proof = ledger.proof(7)
    other = "P0001" if proof["paper_id"] != "P0001" else "P0002"
    old = _set_leaf(7, paper_id=other)
    try:
        assert code_of(ledger.verify_centre, 7) == "LEDGER_MISMATCH"
        assert code_of(ledger.verify, {**proof, "paper_id": other}) == "LEDGER_MISMATCH"
        assert code_of(ledger.verify, ledger.proof(7)) == "LEDGER_MISMATCH"
    finally:
        _set_leaf(7, **old)
    assert ledger.verify_centre(7)


def test_changed_salt_is_detected():
    old = _set_leaf(9, salt=crypto.rand_bytes(16))
    try:
        assert code_of(ledger.verify_centre, 9) == "LEDGER_MISMATCH"
    finally:
        _set_leaf(9, **old)


def test_replaced_root_is_detected():
    with SessionLocal() as db:
        row = db.get(Ledger, EXAM)
        original = (row.root, row.signature)
    fake_root = crypto.sha256(b"another assignment")
    cases = [crypto.sign(crypto.new_ed25519()[0], b"ledger|" + EXAM.encode() + b"|" + fake_root),  # random key
             crypto.sign(centres.system_keypair("ledger")["priv"], b"ledger|" + EXAM.encode() + b"|" + fake_root)]  # real key
    try:
        for sig in cases:
            with SessionLocal() as db:
                row = db.get(Ledger, EXAM)
                row.root, row.signature = fake_root, sig
                db.commit()
            assert code_of(ledger.verify_centre, 1) == "LEDGER_MISMATCH"
    finally:
        with SessionLocal() as db:
            row = db.get(Ledger, EXAM)
            row.root, row.signature = original
            db.commit()
    assert ledger.verify_centre(1)


def test_second_commit_refused():
    with pytest.raises(ledger.LedgerConflict):
        ledger.commit()
    assert client.post("/api/ledger/commit").status_code == 409


def test_verify_all_names_the_tampered_centre():
    assert ledger.verify_all() == {"valid": True, "checked": 500, "bad": []}
    old = _set_leaf(42, paper_id="P0499" if _leaf(42).paper_id != "P0499" else "P0498")
    try:
        result = ledger.verify_all()
        assert result["valid"] is False and result["bad"] == [42]
    finally:
        _set_leaf(42, **old)


def test_api():
    info = client.get("/api/ledger").json()
    assert info["leaves"] == 500 and len(info["root_hex"]) == 64
    proof = client.get("/api/ledger/proof/5").json()
    assert client.post("/api/ledger/verify", json=proof).json() == {"valid": True}
    bad = client.post("/api/ledger/verify", json={**proof, "salt_b64": crypto.b64e(bytes(16))})
    assert bad.status_code == 403 and bad.json()["code"] == "LEDGER_MISMATCH"
    assert client.get("/api/ledger/verify-all").json()["valid"] is True
    assert client.get("/api/ledger/proof/999").status_code == 404
