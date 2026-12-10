"""M3: the three-way lock (trustees, time, centre), approvals, bundles, challenges, manifests, forensics, API."""

import json
import time
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select

from app.core import config, crypto, keystore
from app.core.db import SessionLocal, engine
from app.core.errors import SecurityViolation
from app.core.models import Centre, ReleaseCounter, SealedPaper, utcnow
from app.main import app
from app.modules.bank import service as bank
from app.modules.offline import payload
from app.modules.papers import service as papers
from app.modules.vault import lock, release_service, service as vault, settings, shamir_util
from app.modules.vault.centre_device import CentreDevice
from app.modules.vault.trustee_device import TrusteeDevice

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def world():
    bank.ensure_seeded(7)
    papers.ensure_generated(bytes(32))


def exam(name: str, seconds: int, centres=(12, 13)) -> dict:
    return vault.provision(lock.iso_z(utcnow() + timedelta(seconds=seconds)), exam_id=name, centre_ids=list(centres))


def approve(j: int, exam_id: str) -> dict:
    a = TrusteeDevice(j).approve(exam_id)
    return release_service.submit_approval(a["payload"], a["signature"], a["shares"])


def code_of(fn, *args) -> str:
    with pytest.raises(SecurityViolation) as exc:
        fn(*args)
    return exc.value.code.value


def released(name: str, trustees=(1, 2, 3)) -> None:
    exam(name, -1)
    for j in trustees:
        approve(j, name)


def test_full_collusion_before_T():
    exam("TEST-1", 3600)
    for j in range(1, 6):
        approve(j, "TEST-1")
    assert code_of(release_service.build_bundle, 12, "TEST-1") == "TOO_EARLY"
    store = keystore.load("centre", 12)
    d_c, ex = store["device"]["d"], store["exams"]["TEST-1"]
    shares = [(j, shamir_util.xor(keystore.load("trustee", j)["exams"]["TEST-1"]["wrapped"]["12"],
                                  shamir_util.wrap_pad(d_c, "TEST-1", 12, j))) for j in (1, 2, 3)]
    s_c = shamir_util.combine(shares)  # all trustees plus the centre recover S_c...
    for guess in (crypto.hkdf(d_c, "time|TEST-1|12"), crypto.hkdf(s_c, "time|TEST-1|12"), bytes(32)):
        assert code_of(crypto.aead_decrypt, guess, ex["time_nonce"], ex["time_ct"], "time|TEST-1|12") == "DECRYPT_FAILED"
    k_guess = lock.paper_key(s_c, bytes(16), d_c, "TEST-1", 12)  # ...but without TK_c the paper stays shut
    assert code_of(crypto.aead_decrypt, k_guess, ex["paper_nonce"], ex["paper_ct"], lock.paper_aad("TEST-1", 12, ex["paper_id"])) == "DECRYPT_FAILED"


def test_two_approvals_after_T():
    released("TEST-2", trustees=(1, 2))
    assert code_of(release_service.build_bundle, 12, "TEST-2") == "INSUFFICIENT_APPROVALS"


def test_three_approvals_open_exact_paper():
    released("TEST-3")
    bundle = release_service.build_bundle(12, "TEST-3")
    assert len(bundle) == 158
    assert CentreDevice(12, "TEST-3").open_bundle(bundle) == json.loads(crypto.canonical_json(papers.build_paper_json(12)))


@pytest.mark.parametrize("trio", [(1, 2, 3), (1, 4, 5), (2, 3, 5)])
def test_any_three_trustees(trio):
    name = "TEST-4-" + "".join(map(str, trio))
    released(name, trio)
    assert CentreDevice(13, name).open_bundle(release_service.build_bundle(13, name))["centre_id"] == 13


def _resigned(j: int, **changes) -> tuple[dict, bytes, dict]:
    a = TrusteeDevice(j).approve("TEST-5")
    p = {**a["payload"], **changes}
    return p, crypto.sign(keystore.load("trustee", j)["priv"], crypto.canonical_json(p)), a["shares"]


def test_approval_checks():
    exam("TEST-5", 3600)
    a = TrusteeDevice(1).approve("TEST-5")
    forged = crypto.sign(crypto.new_ed25519()[0], crypto.canonical_json(a["payload"]))
    assert code_of(release_service.submit_approval, a["payload"], forged, a["shares"]) == "BAD_SIGNATURE"
    assert code_of(release_service.submit_approval, {**a["payload"], "trustee_id": 9}, a["signature"], a["shares"]) == "UNKNOWN_TRUSTEE"
    assert release_service.submit_approval(a["payload"], a["signature"], a["shares"])["approvals"] == 1
    assert code_of(release_service.submit_approval, a["payload"], a["signature"], a["shares"]) == "NONCE_REUSED"
    old = lock.iso_z(utcnow() - timedelta(seconds=config.APPROVAL_MAX_AGE_SECONDS + 60))
    assert code_of(release_service.submit_approval, *_resigned(2, issued_at=old)) == "STALE_APPROVAL"
    assert code_of(release_service.submit_approval, *_resigned(2, T="2030-01-01T00:00:00Z")) == "STALE_APPROVAL"
    p, sig, shares = _resigned(2)
    assert code_of(release_service.submit_approval, p, sig, {**shares, "12": crypto.b64e(bytes(16))}) == "BAD_SIGNATURE"
    assert approve(1, "TEST-5")["approvals"] == 1  # the same trustee again counts once


def test_bundle_checks():
    released("TEST-6")
    bundle = release_service.build_bundle(12, "TEST-6")
    flipped = bytearray(bundle)
    flipped[20] ^= 1
    assert code_of(CentreDevice(12, "TEST-6").open_bundle, bytes(flipped)) == "BAD_SIGNATURE"
    assert code_of(CentreDevice(13, "TEST-6").open_bundle, bundle) == "WRONG_TARGET"
    CentreDevice(12, "TEST-6").open_bundle(bundle)
    assert code_of(CentreDevice(12, "TEST-6").open_bundle, bundle) == "REPLAY"
    f = payload.decode(release_service.build_bundle(13, "TEST-6"))
    fake = payload.encode({**f, "sk_t": crypto.rand_bytes(32)}, keystore.load("system", "release")["priv"])
    assert code_of(CentreDevice(13, "TEST-6").open_bundle, fake) == "BAD_CREDENTIAL"
    store = keystore.load("centre", 13)
    original = store["exams"]["TEST-6"]["time_ct"]
    store["exams"]["TEST-6"]["time_ct"] = bytes([original[0] ^ 1]) + original[1:]
    keystore.save("centre", 13, store)
    try:
        assert code_of(CentreDevice(13, "TEST-6").open_bundle, release_service.build_bundle(13, "TEST-6")) == "DECRYPT_FAILED"
    finally:
        store["exams"]["TEST-6"]["time_ct"] = original
        keystore.save("centre", 13, store)
    assert code_of(CentreDevice(13, "TEST-6").open_bundle, bundle + bytes(43)) == "PAYLOAD_TOO_LARGE"


def test_challenge(monkeypatch):
    released("TEST-7")
    nonce, _ = release_service.issue_challenge(12, "TEST-7")
    assert code_of(release_service.check_challenge, 12, nonce, bytes(64), "TEST-7") == "BAD_CREDENTIAL"
    good = CentreDevice(12, "TEST-7").answer_challenge(nonce)
    assert code_of(release_service.check_challenge, 12, nonce, good, "TEST-7") == "BAD_CREDENTIAL"  # nonce already used
    monkeypatch.setattr(settings, "challenge_ttl_seconds", lambda: -1)
    old, _ = release_service.issue_challenge(12, "TEST-7")
    assert code_of(release_service.check_challenge, 12, old, CentreDevice(12, "TEST-7").answer_challenge(old), "TEST-7") == "BAD_CREDENTIAL"
    monkeypatch.undo()
    fresh, _ = release_service.issue_challenge(12, "TEST-7")
    release_service.check_challenge(12, fresh, CentreDevice(12, "TEST-7").answer_challenge(fresh), "TEST-7")
    assert len(release_service.build_bundle(12, "TEST-7")) == 158


def test_manifest_mismatch():
    vault.provision(lock.iso_z(utcnow() + timedelta(hours=1)), centre_ids=[12, 13])
    vault.verify_manifest(12)
    with SessionLocal() as db:
        a, b = db.get(SealedPaper, 12), db.get(SealedPaper, 13)
        a.ciphertext, b.ciphertext = b.ciphertext, a.ciphertext
        db.commit()
    try:
        assert code_of(vault.verify_manifest, 12) == "MANIFEST_MISMATCH"
    finally:
        with SessionLocal() as db:
            a, b = db.get(SealedPaper, 12), db.get(SealedPaper, 13)
            a.ciphertext, b.ciphertext = b.ciphertext, a.ciphertext
            db.commit()
    vault.verify_manifest(12)


def test_nothing_secret_at_rest():
    exam("TEST-9", 3600)
    assert set(keystore.load("centre", 12)["exams"]["TEST-9"]) == {
        "T", "paper_id", "paper_nonce", "paper_ct", "eph_pub", "time_nonce", "time_ct", "pk_T", "last_counter"}
    for j in range(1, 6):
        assert set(keystore.load("trustee", j)["exams"]["TEST-9"]) == {"T", "wrapped"}
    risky = {"s_c", "tk_c", "k_c", "secret", "share", "shares", "sk_t", "key"}
    for table in inspect(engine).get_table_names():
        assert not risky & {c["name"].lower() for c in inspect(engine).get_columns(table)}, table


def test_forensic_key():
    exam("TEST-10A", 3600)
    assert code_of(vault.forensic_key, 12, "TEST-10A") == "TOO_EARLY"
    exam("TEST-10B", -1)
    k = vault.forensic_key(12, "TEST-10B")
    ex = keystore.load("centre", 12)["exams"]["TEST-10B"]
    paper = json.loads(crypto.aead_decrypt(k, ex["paper_nonce"], ex["paper_ct"], lock.paper_aad("TEST-10B", 12, ex["paper_id"])))
    assert paper["paper_id"] == ex["paper_id"] and len(paper["questions"]) == 90


def _main_snapshot() -> tuple:
    with SessionLocal() as db:
        sealed = [(r.centre_id, r.paper_id, r.ciphertext) for r in db.scalars(select(SealedPaper).order_by(SealedPaper.centre_id))]
        counters = [(r.centre_id, r.last_counter) for r in db.scalars(select(ReleaseCounter).order_by(ReleaseCounter.centre_id))]
        statuses = [(r.id, r.status) for r in db.scalars(select(Centre).order_by(Centre.id))]
    return sealed, counters, statuses


def test_throwaway_exams_leave_main_exam_alone():
    before = _main_snapshot()
    released("TEST-11")
    CentreDevice(12, "TEST-11").open_bundle(release_service.build_bundle(12, "TEST-11"))
    assert _main_snapshot() == before


@pytest.mark.slow
def test_full_scale_provisioning():
    started = time.perf_counter()
    out = vault.provision(lock.iso_z(utcnow() + timedelta(hours=1)))
    seconds = time.perf_counter() - started
    print(f"provisioned {out['sealed']} centres in {seconds:.1f} s")
    assert out["sealed"] == 500 and seconds < 60


def test_api(monkeypatch):
    res = client.post("/api/vault/provision", json={"exam_time_iso": lock.iso_z(utcnow() - timedelta(seconds=1))})
    assert res.status_code == 200 and res.json()["sealed"] == 500
    for j in (1, 2, 3):
        assert client.post(f"/api/trustees/{j}/approve").json()["accepted"] is True
    assert client.post("/api/trustees/9/approve").json()["code"] == "UNKNOWN_TRUSTEE"
    status = client.get("/api/release/status").json()
    assert status["approvals"] == 3 and status["time_key_available"] is True and status["offline_total"] == 100
    assert sum(t["approved"] for t in client.get("/api/trustees").json()) == 3
    opened = client.post("/api/centres/1/release-and-open").json()
    assert opened["n_questions"] == 90 and opened["paper"]["centre_id"] == 1
    nonce = crypto.b64d(client.get("/api/centres/2/challenge").json()["nonce_b64"])
    sig = crypto.b64e(CentreDevice(2).answer_challenge(nonce))
    fetched = client.post("/api/centres/2/fetch", json={"nonce_b64": crypto.b64e(nonce), "signature_b64": sig}).json()
    assert fetched["bytes"] == 158
    assert client.post("/api/centres/2/open", json={"bundle_b64": fetched["bundle_b64"]}).json()["paper_id"]
    replay = client.post("/api/centres/2/open", json={"bundle_b64": fetched["bundle_b64"]})
    assert replay.status_code == 403 and replay.json()["code"] == "REPLAY"
    centres = client.get("/api/dashboard/centres").json()
    assert len(centres) == 500 and {c["status"] for c in centres if c["id"] in (1, 2)} == {"opened"}
    assert client.get("/api/vault/manifest/3").json() == {"manifest_ok": True}
    monkeypatch.setattr(config, "TIMESERVER_URL", "http://127.0.0.1:9")
    down = client.post("/api/vault/provision", json={"minutes_from_now": 5})
    assert down.status_code == 503 and "uvicorn timeserver.main:app" in down.json()["detail"]
