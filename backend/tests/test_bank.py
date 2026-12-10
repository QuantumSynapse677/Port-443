"""M1 tests: bank shape, determinism, distinctness, templates, difficulty, and every eSign check."""

import importlib.util
import json
import re
from collections import Counter
from datetime import timedelta

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select
from sklearn.feature_extraction.text import TfidfVectorizer

from app.core import audit, config, crypto, keystore
from app.core.db import SessionLocal, engine
from app.core.errors import SecurityViolation
from app.core.models import EsignCert, Question, utcnow
from app.main import app
from app.modules.bank import esign_mock, generator, service, templates

client = TestClient(app)


@pytest.fixture(scope="module")
def bank():
    service.ensure_seeded(7)
    return service.load_bank()


def code_of(fn, *args) -> str:
    with pytest.raises(SecurityViolation) as exc:
        fn(*args)
    return exc.value.code.value


def own_signed_question(setter_id: str, issued_at, signed_at) -> dict:
    """A question signed with a test-held key under a real ESP certificate (for expiry tests)."""
    priv, pub = crypto.new_ed25519()
    cert = esign_mock._issue_cert(setter_id, pub, issued_at, issued_at + timedelta(seconds=config.CERT_TTL_SECONDS))
    q = {"id": None, "setter_id": setter_id, "topic": 1, "text": "Own-key test question about sorting?",
         "options": ["A", "B", "C", "D"], "answer_index": 0, "difficulty_b": 0.1, "template": None}
    q["content_hash"] = esign_mock.content_hash(q)
    q["signed_at"] = esign_mock.iso(signed_at)
    msg = crypto.canonical_json({"doc_hash": q["content_hash"], "signed_at": q["signed_at"], "cert_id": cert["cert_id"]})
    return {**q, "cert_id": cert["cert_id"], "signature_b64": crypto.b64e(crypto.sign(priv, msg))}


# --- the bank ------------------------------------------------------------------

def test_bank_counts(bank):
    assert len(bank) == 3000
    assert set(Counter(q["topic"] for q in bank).values()) == {300}
    assert set(Counter(q["setter_id"] for q in bank).values()) == {75}
    topics_of = {s: {q["topic"] for q in bank if q["setter_id"] == s} for s in {q["setter_id"] for q in bank}}
    assert all(len(t) == 3 for t in topics_of.values())
    assert all(sum(t in ts for ts in topics_of.values()) == 12 for t in range(10))
    assert sum(q["is_template"] for q in bank) == 600
    assert set(Counter(q["topic"] for q in bank if q["is_template"]).values()) == {60}
    assert all(len(set(q["options"])) == 4 and 0 <= q["answer_index"] <= 3 for q in bank)


def test_bank_deterministic():
    path = config.DATA_DIR / "bank.json"
    generator.generate(8)
    seed8 = path.read_bytes()
    generator.generate(7)
    first = path.read_bytes()
    generator.generate(7)
    assert path.read_bytes() == first
    assert seed8 != first


def test_bank_distinct(bank):
    norm = [generator.normalise_stem(q["text"]) for q in bank]
    assert len(set(norm)) == len(norm)
    x = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True).fit_transform(norm)
    sim = (x @ x.T).toarray()
    np.fill_diagonal(sim, 0)
    assert sim.max() <= 0.85


def test_templates(bank):
    for q in (q for q in bank if q["is_template"]):
        t = q["template"]
        assert templates.render(t["kind"], t["frame"], t["context"], t["defaults"]) == (q["text"], q["options"], q["answer_index"])
        nums = re.findall(r"\d+(?:\.\d+)?", q["text"])
        assert all(str(v) in nums for v in t["defaults"].values())
    for kind, k in templates.KINDS.items():
        values = list(templates.all_values(kind))
        assert len(values) >= 31
        for v in values:
            stem, options, ans = templates.render(kind, 0, "a test scenario", v)
            answer = k.solve(v)
            assert abs(answer * 10 - round(answer * 10)) < 1e-9, (kind, v)  # integer or one decimal
            assert len(set(options)) == 4 and options[ans] == templates._fmt(answer, k)
            assert all(str(x) in re.findall(r"\d+(?:\.\d+)?", stem) for x in v.values())
        a, b = values[0], values[-1]
        assert templates.render(kind, 3, "a test scenario", a)[0] != templates.render(kind, 3, "a test scenario", b)[0]


def test_difficulty(bank):
    b = np.array([q["difficulty_b"] for q in bank])
    assert b.min() >= -2.5 and b.max() <= 2.5
    assert abs(b.mean()) <= 0.15 and 0.8 <= b.std() <= 1.2
    means = {s: np.mean([q["difficulty_b"] for q in bank if q["setter_id"] == s]) for s in {q["setter_id"] for q in bank}}
    assert len(set(round(m, 3) for m in means.values())) > 1


def test_seed_all_signed_and_fast():
    summary = service.seed_bank(7, reset=True)
    assert summary["questions"] == 3000 and summary["setters"] == 40 and summary["templates"] == 600
    assert summary["seconds"] < 60
    cache = {}
    for q in service.load_bank():
        esign_mock.verify_question_signature(q, cache)
    assert len(cache) == 40  # one certificate per setter
    assert service.verify_question("Q0001")["valid"] is True


# --- OTP checks ------------------------------------------------------------------

def test_otp_wrong_three_times_locks():
    r = esign_mock.request_otp("S01")
    wrong = "000000" if r["demo_otp"] != "000000" else "111111"
    for _ in range(3):
        assert code_of(esign_mock.sign_with_otp, r["txn_id"], wrong, "ab" * 32) == "BAD_OTP"
    assert code_of(esign_mock.sign_with_otp, r["txn_id"], r["demo_otp"], "ab" * 32) == "BAD_OTP"


def test_otp_expired(monkeypatch):
    r = esign_mock.request_otp("S02")
    later = utcnow() + timedelta(seconds=config.OTP_TTL_SECONDS + 1)
    monkeypatch.setattr(esign_mock, "_now", lambda: later)
    assert code_of(esign_mock.sign_with_otp, r["txn_id"], r["demo_otp"], "ab" * 32) == "BAD_OTP"


def test_otp_single_use():
    r = esign_mock.request_otp("S03")
    out = esign_mock.sign_with_otp(r["txn_id"], r["demo_otp"], "cd" * 32)
    assert out["cert"]["setter_id"] == "S03" and out["signature_b64"]
    assert code_of(esign_mock.sign_with_otp, r["txn_id"], r["demo_otp"], "cd" * 32) == "BAD_OTP"


def test_unknown_setter():
    assert code_of(esign_mock.request_otp, "S99") == "BAD_CREDENTIAL"


# --- signature checks -----------------------------------------------------------

def _edit_row(qid: str, **changes) -> dict:
    with SessionLocal() as db:
        row = db.get(Question, qid)
        old = {k: getattr(row, k) for k in changes}
        for k, v in changes.items():
            setattr(row, k, v)
        db.commit()
    return old


def test_tampered_text(clean_audit):
    with SessionLocal() as db:
        text = db.get(Question, "Q0005").text
    old = _edit_row("Q0005", text=text.replace(" ", "  ", 1).replace("  ", " which ", 1))
    try:
        assert code_of(service.verify_question, "Q0005") == "BAD_SIGNATURE"
        assert any(e["outcome"] == "blocked" and e["actor"] == "esign-verifier" for e in audit.recent(10))
    finally:
        _edit_row("Q0005", **old)
    assert service.verify_question("Q0005")["valid"]


def test_wrong_setter():
    with SessionLocal() as db:
        original = db.get(Question, "Q0010").setter_id
    other = "S02" if original != "S02" else "S03"
    old = _edit_row("Q0010", setter_id=other)
    try:
        assert code_of(service.verify_question, "Q0010") == "BAD_SIGNATURE"
    finally:
        _edit_row("Q0010", **old)


def test_forged_issuer():
    priv, pub = crypto.new_ed25519()
    forger, _ = crypto.new_ed25519()
    now = utcnow()
    body = esign_mock._cert_body("forged-cert-1", "S04", pub, now, now + timedelta(minutes=15))
    with SessionLocal() as db:
        db.add(EsignCert(id="forged-cert-1", setter_id="S04", pub=pub, issued_at=now,
                         expires_at=now + timedelta(minutes=15), issuer_sig=crypto.sign(forger, crypto.canonical_json(body))))
        db.commit()
    q = {"id": None, "setter_id": "S04", "topic": 2, "text": "Forged question text here?", "options": ["A", "B", "C", "D"],
         "answer_index": 1, "difficulty_b": 0.0, "template": None}
    q["content_hash"], q["signed_at"], q["cert_id"] = esign_mock.content_hash(q), esign_mock.iso(now), "forged-cert-1"
    msg = crypto.canonical_json({"doc_hash": q["content_hash"], "signed_at": q["signed_at"], "cert_id": "forged-cert-1"})
    q["signature_b64"] = crypto.b64e(crypto.sign(priv, msg))
    assert code_of(esign_mock.verify_question_signature, q) == "BAD_SIGNATURE"


def test_expired_certificate():
    past = utcnow() - timedelta(hours=2)
    esign_mock.verify_question_signature(own_signed_question("S05", past, past + timedelta(minutes=5)))  # inside window: passes
    late = own_signed_question("S05", past, past + timedelta(seconds=config.CERT_TTL_SECONDS + 60))
    assert code_of(esign_mock.verify_question_signature, late) == "CERT_EXPIRED"


def test_unsigned():
    q = {"id": "QX", "setter_id": "S01", "topic": 0, "text": "Unsigned?", "options": ["A", "B", "C", "D"],
         "answer_index": 0, "difficulty_b": 0.0, "template": None}
    assert code_of(esign_mock.verify_question_signature, q) == "UNSIGNED_CONTENT"


# --- API -----------------------------------------------------------------------

def test_api_flow():
    question = {"setter_id": "S06", "topic": 2, "text": "Which scheduler suits an interactive time-sharing system best?",
                "options": ["Round robin", "FCFS", "SJF", "Priority without ageing"], "answer_index": 0, "difficulty_b": -0.4}
    doc_hash = client.post("/api/esign/hash", json={"question": question}).json()["doc_hash"]
    otp = client.post("/api/esign/otp", json={"setter_id": "S06"}).json()
    signed = client.post("/api/esign/sign", json={"txn_id": otp["txn_id"], "otp": otp["demo_otp"], "doc_hash": doc_hash}).json()
    payload = {"question": question, "signature_b64": signed["signature_b64"], "cert_id": signed["cert"]["cert_id"],
               "signed_at": signed["signed_at"]}
    qid = None
    try:
        res = client.post("/api/questions/submit", json=payload)
        assert res.status_code == 200 and res.json()["status"] == "accepted"
        qid = res.json()["question_id"]
        assert qid == "Q3001"
        assert client.get(f"/api/esign/certs/{signed['cert']['cert_id']}").json()["setter_id"] == "S06"
        changed = {**payload, "question": {**question, "text": question["text"].replace("best", "worst")}}
        blocked = client.post("/api/questions/submit", json=changed)
        assert blocked.status_code == 403
        body = blocked.json()
        assert set(body) == {"blocked", "code", "reason", "detail"} and body["blocked"] is True
        assert body["code"] == "BAD_SIGNATURE"
    finally:
        if qid:
            with SessionLocal() as db:
                db.delete(db.get(Question, qid))
                db.commit()
            service._clear_cache()


def test_submit_bad_shape_is_422():
    q = {"setter_id": "S06", "topic": 2, "text": "Duplicate options question?", "options": ["A", "A", "C", "D"],
         "answer_index": 0, "difficulty_b": 0.0}
    res = client.post("/api/questions/submit", json={"question": q, "signature_b64": "AA==", "cert_id": "x", "signed_at": "x"})
    assert res.status_code == 422


def test_no_secrets_persisted():
    for table in inspect(engine).get_table_names():
        for col in inspect(engine).get_columns(table):
            assert not any(w in col["name"].lower() for w in ("otp", "priv", "secret")), (table, col["name"])
    assert not (config.KEYSTORE_DIR / "setter").exists()  # setter signing keys are never saved
    assert set(keystore.load("system", "esp")) == {"priv", "pub"}
    for path in config.KEYSTORE_DIR.rglob("*.json"):
        assert "otp" not in json.loads(path.read_text(encoding="utf-8"))
    r = esign_mock.request_otp("S07")
    txn = esign_mock._TXNS[r["txn_id"]]
    assert set(txn) == {"setter_id", "otp_hash", "expires_at", "attempts", "used"}
    assert r["demo_otp"] not in json.dumps({k: str(v) for k, v in txn.items()})
    assert all(r["demo_otp"] not in json.dumps(e["detail"]) for e in audit.recent(500))


def test_questions_endpoint_hides_answers():
    res = client.get("/api/bank/questions", params={"limit": 50, "topic": 3})
    data = res.json()
    assert res.status_code == 200 and data["total"] == 300 and len(data["items"]) == 50
    assert all("answer_index" not in i and "options" not in i for i in data["items"])
    stats = client.get("/api/bank/stats").json()
    assert stats["questions"] == 3000 and stats["signed"] == 3000 and len(stats["per_topic"]) == 10
    setters = client.get("/api/bank/setters").json()
    assert len(setters) == 40 and all(len(s["vid_hint"]) == 4 for s in setters)
    assert client.get("/api/questions/Q9999/verify").status_code == 404


def test_render_with_values():
    q = next(q for q in service.load_bank() if q["is_template"])
    if importlib.util.find_spec("app.modules.papers.service") is None:
        assert service.render_question(q["id"], 1)["text"] == q["text"]  # defaults while M2 is missing
    name, allowed = next(iter(q["template"]["params"].items()))
    other = next(v for v in allowed if v != q["template"]["defaults"][name])
    assert service.render_with_values(q, {name: other})["text"] != q["text"]
    with pytest.raises(ValueError):
        service.render_with_values(q, {name: -12345})
