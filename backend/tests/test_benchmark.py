"""M7 benchmark: leak rules, metrics on hand-built cases, a small run, and the background API."""

import json
import time
from collections import Counter

import pytest
from fastapi.testclient import TestClient

from app.core import config
from app.main import app
from app.modules.bank import service as bank
from app.modules.benchmark import leakgen, metrics, runner
from app.modules.papers import service as papers
from app.modules.trace import index

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def world():
    bank.ensure_seeded(7)
    papers.ensure_generated(bytes(32))
    index.reload()


@pytest.fixture(autouse=True)
def embeddings_off(monkeypatch):
    monkeypatch.setenv("GHOST_TRACE_EMBEDDINGS", "off")


def test_leak_rules_and_shares():
    suite = leakgen.generate_suite(1000, 7)
    shares = Counter(leak["truth"]["category"] for leak in suite)
    expected = dict(leakgen.SHARES)
    for cat, share in expected.items():
        assert abs(shares[cat] / 1000 - share) <= 0.03, cat
    for leak in suite:
        t = leak["truth"]
        assert 20 <= t["n"] <= 90 and len(t["papers"]) <= 3 and t["edit"] <= 0.10 and t["decoy"] <= 0.20
        if t["category"] == "setter":
            assert t["n"] <= 75


def _result(verdict, papers_=(), centres=(), conf=0.95, setter=None):
    hyps = [{"papers": list(papers_), "centres": list(centres), "log_score": 0.0, "confidence": conf, "explained": 5}] if papers_ or centres else []
    return {"verdict": verdict, "confidence": conf, "hypotheses": hyps,
            "setter_suspects": [{"setter_id": setter, "share": 1.0}] if setter else []}


def test_metrics_on_hand_built_cases():
    truths = [
        {"category": "single", "papers": ["P0001"], "centres": [1], "setter": None, "decoy_sources": ["P0009"], "edit": 0.0, "decoy": 0.1},
        {"category": "fabricated", "papers": [], "centres": [], "setter": None, "decoy_sources": [], "edit": 0.0, "decoy": 0.0},
        {"category": "mixed2", "papers": ["P0002", "P0003"], "centres": [2, 3], "setter": None, "decoy_sources": [], "edit": 0.05, "decoy": 0.0},
        {"category": "setter", "papers": [], "centres": [], "setter": "S04", "decoy_sources": [], "edit": 0.0, "decoy": 0.0},
        {"category": "single", "papers": ["P0005"], "centres": [5], "setter": None, "decoy_sources": ["P0006"], "edit": 0.0, "decoy": 0.15},
    ]
    results = [
        _result("SINGLE_SOURCE", ["P0001"], [1]),
        _result("SINGLE_SOURCE", ["P0007"], [7]),  # a fabricated leak blamed on centre 7: false accusation
        _result("MIXED_SOURCE", ["P0002", "P0003"], [2, 3]),
        _result("SETTER_MEMORY", setter="S04"),
        _result("MIXED_SOURCE", ["P0005", "P0006"], [5, 6]),  # framed: decoy paper in the top hypothesis
    ]
    assert metrics.single_top1(truths, results) == 0.5
    assert metrics.mixed_scores(truths, results) == {"mixed_exact": 1.0, "mixed_recall": 1.0, "mixed_jaccard": 1.0}
    assert metrics.setter_accuracy(truths, results) == 1.0
    assert metrics.fabricated_scores(truths, results) == {"fabricated_precision": 0.0, "fabricated_recall": 0.0}
    fa = metrics.false_accusations(truths, results)
    assert fa["false_accusations"] == 2 and fa["false_accusation_by_category"]["fabricated"] == 1.0
    assert metrics.framing_resistance(truths, results) == 0.5
    assert metrics.confusion(truths, results)["matrix"][metrics.CATEGORIES.index("fabricated")][0] == 1


def test_small_run_writes_results():
    out = runner.run(n=40, seed=3)
    data = json.loads((config.DATA_DIR / runner.RESULTS_FILE).read_text(encoding="utf-8"))
    assert data == json.loads(json.dumps(out))
    for key in ("seed", "n", "created_at", "git_commit", "embeddings", "threshold", "metrics", "charts", "examples"):
        assert key in data
    for key in ("single_top1", "single_top3", "mixed_exact", "mixed_recall", "mixed_jaccard", "setter_accuracy",
                "fabricated_precision", "fabricated_recall", "false_accusation_rate", "false_accusations",
                "false_accusation_by_category", "framing_resistance", "timing"):
        assert key in data["metrics"]
    assert set(data["charts"]) == {"by_category", "by_decoy", "by_edit", "calibration", "confusion"}


def test_api():
    assert client.post("/api/benchmark/run", json={"n": 10, "seed": 5}).json()["status"] == "running"
    assert client.post("/api/benchmark/run", json={"n": 10, "seed": 5}).status_code == 409
    deadline = time.time() + 120
    while client.get("/api/benchmark/status").json()["status"] == "running" and time.time() < deadline:
        time.sleep(0.5)
    status = client.get("/api/benchmark/status").json()
    assert status["status"] == "done" and status["done"] == 10
    assert client.get("/api/benchmark/results").json()["n"] == 10
