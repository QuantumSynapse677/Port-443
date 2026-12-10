"""Paper orchestration: verified input, generation, the encrypted forensic index, paper JSON and reports."""

import json
import threading
import time
from collections import Counter

import numpy as np
from sqlalchemy import func, select

from app.core import audit, config, crypto, keystore
from app.core.db import SessionLocal, init_db
from app.core.errors import SecurityViolation
from app.core.models import Paper, SealedPaper, utcnow
from app.modules.bank import esign_mock
from app.modules.bank import service as bank
from app.modules.papers import fairness, generator, variants

INDEX_FILE = "forensic_index.bin"
REPORT_FILE = "generation_report.json"
_lock = threading.Lock()
_index_cache: dict = {"mtime": None, "data": None}


class RegenerationRefused(Exception):
    """The vault has already sealed papers; regenerating would orphan them."""


def eligible_questions() -> list[dict]:
    """Accepted bank questions whose eSign verifies. Failures are excluded (the verifier audits each one)."""
    questions, cache, excluded = [], {}, 0
    for q in bank.reload_bank():
        try:
            esign_mock.verify_question_signature(q, cache)
            questions.append(q)
        except SecurityViolation:
            excluded += 1
    audit.log("papers", "verify-bank", "ok", {"checked": len(questions) + excluded, "excluded": excluded})
    return questions


# --- forensic index ------------------------------------------------------------

def _forensic_key() -> bytes:
    with _lock:
        if not keystore.exists("system", "forensic"):
            keystore.save("system", "forensic", {"key": crypto.rand_bytes(32)})
    return keystore.load("system", "forensic")["key"]


def _write_index(data: dict) -> None:
    nonce, ct = crypto.aead_encrypt(_forensic_key(), crypto.canonical_json(data), f"forensic|{config.EXAM_ID}")
    (config.DATA_DIR / INDEX_FILE).write_bytes(nonce + ct)
    _index_cache["mtime"] = None


def forensic_index() -> dict:
    """Decrypted index with int centre keys; cached by file time. A wrong key raises DECRYPT_FAILED."""
    path = config.DATA_DIR / INDEX_FILE
    mtime = path.stat().st_mtime_ns  # FileNotFoundError before generation
    if _index_cache["mtime"] != mtime:
        blob = path.read_bytes()
        raw = json.loads(crypto.aead_decrypt(_forensic_key(), blob[:12], blob[12:], f"forensic|{config.EXAM_ID}"))
        raw["assignment"] = {int(c): p for c, p in raw["assignment"].items()}
        raw["variants"] = {q: {int(c): v for c, v in cs.items()} for q, cs in raw["variants"].items()}
        _index_cache.update(mtime=mtime, data=raw)
    return _index_cache["data"]


def variant_values(centre_id: int, qid: str) -> dict:
    """This centre's values for a template question; {} for other questions; KeyError if qid is not in its paper."""
    idx = forensic_index()
    if qid not in idx["papers"][idx["assignment"][centre_id]]:
        raise KeyError(f"{qid} is not in centre {centre_id}'s paper")
    return dict(idx["variants"].get(qid, {}).get(centre_id, {}))


def build_paper_json(centre_id: int) -> dict:
    """The paper the vault seals for a centre: 90 questions with that centre's numbers, no answers."""
    idx = forensic_index()
    pid = idx["assignment"][centre_id]
    questions = [bank.render_with_values(bank.get_question(qid), variant_values(centre_id, qid)) for qid in idx["papers"][pid]]
    return {"exam_id": config.EXAM_ID, "paper_id": pid, "centre_id": centre_id, "questions": questions}


# --- generation ----------------------------------------------------------------

def _report(questions: list[dict], papers: dict, gen: dict, excluded: int, seconds: float, commitment: str) -> dict:
    from scipy import sparse  # heavy: imported on use

    pos = {q["id"]: i for i, q in enumerate(questions)}
    rows = [[pos[q] for q in qs] for qs in papers.values()]
    P = fairness.prob_matrix([q["difficulty_b"] for q in questions])
    target = fairness.targets(P, np.array([q["topic"] for q in questions]))
    E = fairness.expected_scores(P, rows)
    m = sparse.csr_matrix((np.ones(sum(map(len, rows))), ([i for i, r in enumerate(rows) for _ in r], sum(rows, []))),
                          shape=(len(rows), len(questions)))
    overlap = (m @ m.T).toarray()
    np.fill_diagonal(overlap, 0)
    exposure = np.asarray(m.sum(axis=0)).ravel()
    tops = [sorted(Counter(questions[i]["setter_id"] for i in r).values(), reverse=True) + [0, 0] for r in rows]
    n = len(rows)
    return {"papers": n, "seed_commitment": commitment,
            "fairness": {str(float(t)): {"min": round(float(E[:, k].min()), 3), "max": round(float(E[:, k].max()), 3),
                                         "spread": round(float(E[:, k].max() - E[:, k].min()), 3),
                                         "target": round(float(target[k]), 3)} for k, t in enumerate(fairness.THETAS)},
            "max_overlap": int(overlap.max()), "mean_overlap": round(float(overlap.sum() / (n * (n - 1))), 3),
            "max_setter_in_paper": max(t[0] for t in tops), "max_pair": max(t[0] + t[1] for t in tops),
            "max_triple": max(t[0] + t[1] + t[2] for t in tops),
            "exposure": {"min": int(exposure.min()), "max": int(exposure.max()), "mean": round(float(exposure.mean()), 2)},
            "excluded_questions": excluded, "restarts": gen["restarts"], "timings": gen["timings"],
            "seconds": seconds, "generated_at": esign_mock.iso(utcnow())}


def _sealed_count() -> int:
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(SealedPaper))


def generate_all(seed: bytes | None = None, force: bool = False) -> dict:
    """Generate all papers, the assignment and the variants; write the encrypted forensic index and the report."""
    init_db()
    if seed is not None and not config.DEMO_MODE:
        raise PermissionError("A fixed seed is allowed only in DEMO_MODE.")
    if _sealed_count() and not (force and config.DEMO_MODE):
        raise RegenerationRefused("Papers are already sealed by the vault; regeneration is refused.")
    started = time.perf_counter()
    seed = seed if seed is not None else crypto.rand_bytes(32)
    commitment = crypto.sha256(seed).hex()
    questions = eligible_questions()
    excluded = len(bank.load_bank()) - len(questions)
    gen = generator.generate(questions, seed)
    assignment = generator.assign(seed, list(gen["papers"]))
    var = variants.compute(gen["papers"], assignment, {q["id"]: q for q in questions})
    keystore.save("system", "paper_seed", {"seed": seed, "commitment": commitment, "created_at": esign_mock.iso(utcnow())})
    _write_index({"exam_id": config.EXAM_ID, "seed_commitment": commitment, "papers": gen["papers"],
                  "assignment": {str(c): p for c, p in assignment.items()},
                  "variants": {q: {str(c): v for c, v in cs.items()} for q, cs in var.items()}})
    with SessionLocal() as db:
        for pid in gen["papers"]:
            db.merge(Paper(id=pid, exam_id=config.EXAM_ID, seed_commitment=commitment))
        db.commit()
    report = _report(questions, gen["papers"], gen, excluded, round(time.perf_counter() - started, 2), commitment)
    (config.DATA_DIR / REPORT_FILE).write_text(json.dumps(report, indent=1), encoding="utf-8")
    audit.log("papers", "generate", "ok", {"papers": report["papers"], "seconds": report["seconds"], "seed_commitment": commitment})
    return report


def get_report() -> dict | None:
    path = config.DATA_DIR / REPORT_FILE
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def ensure_generated(seed: bytes | None = None) -> dict:
    """Generate once; later calls return the saved report. Other modules' tests call ensure_generated(bytes(32))."""
    if (config.DATA_DIR / INDEX_FILE).exists() and get_report():
        return get_report()
    return generate_all(seed)


def fairness_report(n_curves: int = 20) -> dict:
    idx, by_id = forensic_index(), {q["id"]: q for q in bank.load_bank()}
    report = get_report() or {}
    pids = sorted(idx["papers"])
    picks = [pids[int(i)] for i in np.linspace(0, len(pids) - 1, n_curves)]
    curves = []
    for pid in picks:
        b = np.array([by_id[q]["difficulty_b"] for q in idx["papers"][pid]])
        exp = fairness.prob_matrix(b, fairness.CURVE_THETAS).sum(axis=0)
        curves.append({"paper_id": pid, "points": [{"theta": float(t), "expected": round(float(e), 3)}
                                                   for t, e in zip(fairness.CURVE_THETAS, exp)]})
    fair = report.get("fairness", {})
    return {"thetas": [float(t) for t in fairness.THETAS], "target": {k: v["target"] for k, v in fair.items()},
            "spread": {k: v["spread"] for k, v in fair.items()}, "band": 0.25, "curves": curves}


def reproduce(seed_hex: str) -> dict:
    """Check a revealed seed: its hash must match the commitment, and regenerating in memory must give the same papers and assignment."""
    seed = bytes.fromhex(seed_hex)
    idx = forensic_index()
    if crypto.sha256(seed).hex() != idx["seed_commitment"]:
        return {"seed_commitment_ok": False, "matches": False}
    gen = generator.generate(eligible_questions(), seed)
    matches = gen["papers"] == idx["papers"] and generator.assign(seed, list(gen["papers"])) == idx["assignment"]
    return {"seed_commitment_ok": True, "matches": matches}
