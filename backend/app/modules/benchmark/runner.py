"""Runs the leak suite through the tracer and writes data/benchmark_results.json (never by hand)."""

import json
import subprocess
import time

from app.core import config
from app.core.models import utcnow
from app.modules.benchmark import leakgen, metrics
from app.modules.trace import index, service, settings
from app.modules.trace.parse import parse

RESULTS_FILE = "benchmark_results.json"


def _git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=5,
                              cwd=config.BACKEND_DIR).stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _examples(suite, results) -> list[dict]:
    out = []
    for leak, r in zip(suite, results):
        if not metrics.correct(leak["truth"], r):
            t = leak["truth"]
            out.append({"id": leak["id"], "category": t["category"], "truth": {k: t[k] for k in ("papers", "setter", "n", "edit", "decoy")},
                        "predicted": {"verdict": r["verdict"], "confidence": r["confidence"], "top_papers": metrics.top_papers(r)}})
        if len(out) == 3:
            break
    return out


def summarise(suite, results, seconds, seed, embeddings) -> dict:
    truths = [leak["truth"] for leak in suite]
    m = {"single_top1": metrics.single_top1(truths, results), "single_top3": metrics.single_top3(truths, results),
         **metrics.mixed_scores(truths, results), "setter_accuracy": metrics.setter_accuracy(truths, results),
         **metrics.fabricated_scores(truths, results), **metrics.false_accusations(truths, results),
         "framing_resistance": metrics.framing_resistance(truths, results), "timing": metrics.timing(seconds)}
    charts = {"by_category": metrics.by_category(truths, results),
              "by_decoy": metrics.by_bins(truths, results, "decoy", [0, 0.05, 0.10, 0.15, 0.20]),
              "by_edit": metrics.by_bins(truths, results, "edit", [0, 0.025, 0.05, 0.075, 0.10]),
              "calibration": metrics.calibration(truths, results), "confusion": metrics.confusion(truths, results)}
    return {"seed": seed, "n": len(suite), "created_at": utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), "git_commit": _git_commit(),
            "embeddings": embeddings, "threshold": settings.get("ACCEPT_THRESHOLD"), "metrics": m, "charts": charts,
            "examples": _examples(suite, results)}


def run(n: int = 1000, seed: int = 7, progress=None) -> dict:
    suite = leakgen.generate_suite(n, seed)
    parsed = [parse(leak["text"]) for leak in suite]
    embeddings = index.model() is not None
    all_emb = index.embed([it.stem for items in parsed for it in items]) if embeddings else None
    results, seconds, offset = [], [], 0
    for k, items in enumerate(parsed):
        emb = all_emb[offset:offset + len(items)] if embeddings else None
        offset += len(items)
        started = time.perf_counter()
        results.append(service.trace_items(items, embeddings=emb))
        seconds.append(time.perf_counter() - started)
        if progress:
            progress(k + 1, len(parsed))
    out = summarise(suite, results, seconds, seed, embeddings)
    (config.DATA_DIR / RESULTS_FILE).write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out
