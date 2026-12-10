"""M2 tests: paper constraints, fairness, overlap, signed input, reproducibility, variants, forensic index, API."""

import json
import re
import time
from collections import Counter

import numpy as np
import pytest
from fastapi.testclient import TestClient
from scipy import sparse

from app.core import audit, config, crypto
from app.core.db import SessionLocal
from app.core.errors import SecurityViolation
from app.core.models import Question
from app.main import app
from app.modules.bank import service as bank
from app.modules.papers import fairness, generator, service

client = TestClient(app)


@pytest.fixture(scope="module")
def idx():
    bank.ensure_seeded(7)
    service.ensure_generated(bytes(32))
    return service.forensic_index()


@pytest.fixture(scope="module")
def by_id(idx):
    return {q["id"]: q for q in bank.load_bank()}


def test_counts_and_topics(idx, by_id):
    assert sorted(idx["papers"]) == [f"P{i:04d}" for i in range(1, 501)]
    for qids in idx["papers"].values():
        assert len(qids) == 90 and len(set(qids)) == 90
        assert set(Counter(by_id[q]["topic"] for q in qids).values()) == {9}
    assert sorted(idx["assignment"]) == list(range(1, 501))
    assert sorted(idx["assignment"].values()) == sorted(idx["papers"])


def test_setter_caps(idx, by_id):
    for qids in idx["papers"].values():
        top = sorted(Counter(by_id[q]["setter_id"] for q in qids).values(), reverse=True) + [0, 0]
        assert top[0] <= 6 and top[0] + top[1] <= 10 and top[0] + top[1] + top[2] <= 14


def test_fairness(idx, by_id):
    eligible = list(by_id.values())
    P = fairness.prob_matrix([q["difficulty_b"] for q in eligible])
    target = fairness.targets(P, np.array([q["topic"] for q in eligible]))
    pos = {q["id"]: i for i, q in enumerate(eligible)}
    E = fairness.expected_scores(P, [[pos[q] for q in qs] for qs in idx["papers"].values()])
    assert ((E.max(axis=0) - E.min(axis=0)) <= 0.5).all()
    assert (np.abs(E - target) <= 0.25).all()


def test_overlap_and_exposure(idx):
    qids = sorted({q for qs in idx["papers"].values() for q in qs})
    col = {q: i for i, q in enumerate(qids)}
    rows = [r for r, qs in enumerate(idx["papers"].values()) for _ in qs]
    cols = [col[q] for qs in idx["papers"].values() for q in qs]
    m = sparse.csr_matrix((np.ones(len(rows)), (rows, cols)), shape=(500, len(qids)))
    overlap = (m @ m.T).toarray()
    np.fill_diagonal(overlap, 0)
    exposure = np.asarray(m.sum(axis=0)).ravel()
    print(f"max overlap {int(overlap.max())}, exposure min {int(exposure.min())} max {int(exposure.max())}")
    assert overlap.max() <= 12 and exposure.max() <= 25


def test_only_signed_questions(idx, clean_audit):
    with SessionLocal() as db:
        row = db.get(Question, "Q0003")
        original = row.text
        row.text = original + " Edited after signing."
        db.commit()
    try:
        ids = {q["id"] for q in service.eligible_questions()}
        assert "Q0003" not in ids and len(ids) == 2999
        entries = audit.recent(20)
        assert any(e["outcome"] == "blocked" and "Q0003" in e["action"] for e in entries)
        assert any(e["action"] == "verify-bank" and e["detail"]["excluded"] == 1 for e in entries)
    finally:
        with SessionLocal() as db:
            db.get(Question, "Q0003").text = original
            db.commit()
        bank.reload_bank()


def test_reproducible(idx):
    assert service.reproduce(bytes(32).hex()) == {"seed_commitment_ok": True, "matches": True}
    assert service.reproduce((b"\x01" * 32).hex())["seed_commitment_ok"] is False


def test_variants_unique_per_question(idx, by_id):
    centres_of = Counter()
    for c, pid in idx["assignment"].items():
        for q in idx["papers"][pid]:
            if by_id[q]["template"]:
                centres_of[q] += 1
    assert centres_of and set(centres_of) == set(idx["variants"])
    for qid, per_centre in idx["variants"].items():
        values = [json.dumps(v, sort_keys=True) for v in per_centre.values()]
        assert len(values) == centres_of[qid] and len(set(values)) == len(values)
        assert json.dumps(by_id[qid]["template"]["defaults"], sort_keys=True) not in values


def test_variant_values_deterministic(idx, by_id):
    pid = idx["assignment"][7]
    qid = next(q for q in idx["papers"][pid] if by_id[q]["template"])
    assert service.variant_values(7, qid) == service.variant_values(7, qid) != {}
    plain = next(q for q in idx["papers"][pid] if not by_id[q]["template"])
    assert service.variant_values(7, plain) == {}
    missing = next(q for q in by_id if q not in idx["papers"][pid])
    with pytest.raises(KeyError):
        service.variant_values(7, missing)


def test_forensic_index_is_encrypted(idx, monkeypatch):
    blob = (config.DATA_DIR / service.INDEX_FILE).read_bytes()
    assert b"Q0001" not in blob and b"papers" not in blob
    monkeypatch.setattr(service, "_forensic_key", lambda: crypto.rand_bytes(32))
    monkeypatch.setitem(service._index_cache, "mtime", None)
    with pytest.raises(SecurityViolation) as exc:
        service.forensic_index()
    assert exc.value.code.value == "DECRYPT_FAILED"


def test_build_paper_json(idx, by_id):
    paper = service.build_paper_json(12)
    assert paper["paper_id"] == idx["assignment"][12] and len(paper["questions"]) == 90
    for q in paper["questions"]:
        assert set(q) == {"qid", "topic", "text", "options"}
        values = service.variant_values(12, q["qid"])
        numbers = re.findall(r"\d+(?:\.\d+)?", q["text"])
        assert all(str(v) in numbers for v in values.values())
        if values:
            assert q["text"] != by_id[q["qid"]]["text"]


def test_api(idx):
    before = {k: idx[k] for k in ("papers", "assignment")}
    res = client.post("/api/papers/generate", json={"seed_hex": bytes(32).hex(), "force": True})
    assert res.status_code == 200 and res.json()["papers"] == 500
    after = service.forensic_index()
    assert {k: after[k] for k in ("papers", "assignment")} == before
    report = client.get("/api/papers/report").json()
    assert set(report["fairness"]) == {"-1.0", "0.0", "1.0"} and report["max_overlap"] <= 12
    fair = client.get("/api/papers/fairness").json()
    assert len(fair["curves"]) == 20 and len(fair["curves"][0]["points"]) == 25 and fair["band"] == 0.25


@pytest.mark.slow
def test_runtime():
    questions = service.eligible_questions()
    started = time.perf_counter()
    out = generator.generate(questions, crypto.rand_bytes(32))
    seconds = time.perf_counter() - started
    print(f"full generation with a fresh seed: {seconds:.1f} s, restarts {out['restarts']}, timings {out['timings']}")
    assert len(out["papers"]) == 500 and seconds < 120
