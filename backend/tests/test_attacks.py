"""M8 attack console: every attack is blocked by its named check, the control succeeds, and the live state is untouched."""

import hashlib
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core import audit, config
from app.core.db import SessionLocal
from app.core.models import Approval, Ledger, ReleaseCounter, SealedPaper, utcnow
from app.main import app
from app.modules.attacks import catalog, service
from app.modules.vault import lock
from tests.world import open_main_exam

client = TestClient(app)
ATTACKS = [a for a in catalog.ATTACKS if a["category"] != "control"]


@pytest.fixture(scope="module", autouse=True)
def world():
    open_main_exam(list(range(1, 21)), [], T=lock.iso_z(utcnow() + timedelta(hours=1)))


@pytest.mark.parametrize("attack", ATTACKS, ids=[a["id"] for a in ATTACKS])
def test_attack_is_blocked(attack):
    r = service.run_attack(attack["id"])
    assert r["blocked"] is True and r["code"] == attack["expected_code"], r
    assert r["steps"] and r["check"]


def test_control_succeeds():
    r = service.run_attack("legit_release")
    assert r["blocked"] is False and r["code"] is None and r["check"] == "full release path", r


def _snapshot() -> dict:
    with SessionLocal() as db:
        root = db.get(Ledger, config.EXAM_ID).root
        counters = [(r.centre_id, r.last_counter) for r in db.scalars(select(ReleaseCounter).order_by(ReleaseCounter.centre_id))]
        sealed = hashlib.sha256(b"".join(r.ciphertext for r in db.scalars(select(SealedPaper).order_by(SealedPaper.centre_id)))).hexdigest()
        approvals = [(r.trustee_id, r.nonce) for r in db.scalars(select(Approval).order_by(Approval.id))]
    files = {str(p.relative_to(config.KEYSTORE_DIR)): hashlib.sha256(p.read_bytes()).hexdigest() for p in config.KEYSTORE_DIR.rglob("*.json")}
    return {"root": root, "counters": counters, "sealed": sealed, "approvals": approvals, "keystore": files}


def test_run_all_leaves_main_state_unchanged():
    before = _snapshot()
    out = service.run_all()
    print(f"run_all: {out['blocked']}/{out['total']} blocked, control ok {out['control_ok']}, {out['seconds']} s")
    for r in out["results"]:
        print(f"  {r['attack_id']:<26} blocked={r['blocked']!s:<5} code={r['code']}")
    assert out["blocked"] == out["total"] == 13 and out["control_ok"] is True
    assert out["seconds"] < 30
    assert _snapshot() == before
    assert audit.verify_chain()


def test_preconditions(monkeypatch):
    assert service.preconditions() == {"ready": True, "missing": []}
    monkeypatch.setattr(service, "_ledger_committed", lambda: False)
    monkeypatch.setattr(service, "_papers_generated", lambda: False)
    assert service.preconditions() == {"ready": False, "missing": ["papers generated", "ledger committed"]}
    assert client.post("/api/attacks/forged_approval/run").status_code == 409


def test_api():
    assert len(client.get("/api/attacks").json()) == 14
    assert client.get("/api/attacks/preconditions").json()["ready"] is True
    r = client.post("/api/attacks/replayed_approval/run").json()
    assert r["blocked"] is True and r["code"] == "NONCE_REUSED" and r["audit_seq"] >= 1
    assert client.post("/api/attacks/no_such_attack/run").status_code == 404
