"""Benchmark metrics: pure functions over (truths, results)."""

import numpy as np

VERDICTS = ["SINGLE_SOURCE", "MIXED_SOURCE", "SETTER_MEMORY", "FABRICATED", "INCONCLUSIVE"]
CATEGORIES = ["single", "mixed", "setter", "fabricated", "ocr"]


def group(truth: dict) -> str:
    return "mixed" if truth["category"] in ("mixed2", "mixed3") else truth["category"]


def top_papers(result: dict) -> list[str]:
    return result["hypotheses"][0]["papers"] if result["hypotheses"] else []


def correct(truth: dict, result: dict) -> bool:
    g = group(truth)
    if g in ("single", "ocr"):
        return top_papers(result) == truth["papers"]
    if g == "mixed":
        return set(top_papers(result)) == set(truth["papers"])
    if g == "setter":
        return result["verdict"] == "SETTER_MEMORY" and bool(result["setter_suspects"]) and result["setter_suspects"][0]["setter_id"] == truth["setter"]
    return result["verdict"] == "FABRICATED"


def _share(flags: list[bool]) -> float:
    return round(float(np.mean(flags)), 4) if flags else 0.0


def single_top1(truths, results) -> float:
    return _share([top_papers(r) == t["papers"] for t, r in zip(truths, results) if group(t) in ("single", "ocr")])


def single_top3(truths, results) -> float:
    return _share([any(h["papers"] == t["papers"] for h in r["hypotheses"][:3]) for t, r in zip(truths, results) if group(t) in ("single", "ocr")])


def mixed_scores(truths, results) -> dict:
    pairs = [(set(t["papers"]), set(top_papers(r))) for t, r in zip(truths, results) if group(t) == "mixed"]
    return {"mixed_exact": _share([a == b for a, b in pairs]), "mixed_recall": _share([a <= b for a, b in pairs]),
            "mixed_jaccard": round(float(np.mean([len(a & b) / len(a | b) for a, b in pairs])), 4) if pairs else 0.0}


def setter_accuracy(truths, results) -> float:
    return _share([correct(t, r) for t, r in zip(truths, results) if group(t) == "setter"])


def fabricated_scores(truths, results) -> dict:
    pred = [r["verdict"] == "FABRICATED" for r in results]
    real = [group(t) == "fabricated" for t in truths]
    tp = sum(p and a for p, a in zip(pred, real))
    return {"fabricated_precision": round(tp / max(sum(pred), 1), 4), "fabricated_recall": round(tp / max(sum(real), 1), 4)}


def false_accusation(truth: dict, result: dict) -> bool:
    """The top hypothesis is confident (>= 0.8) and names a centre that was not a true source."""
    if not result["hypotheses"]:
        return False
    h = result["hypotheses"][0]
    return h["confidence"] >= 0.8 and bool(set(h["centres"]) - set(truth["centres"]))


def false_accusations(truths, results) -> dict:
    flags = [false_accusation(t, r) for t, r in zip(truths, results)]
    by_cat = {c: _share([f for f, t in zip(flags, truths) if group(t) == c]) for c in CATEGORIES}
    return {"false_accusation_rate": _share(flags), "false_accusations": int(sum(flags)), "false_accusation_by_category": by_cat}


def framing_resistance(truths, results) -> float:
    return _share([not (set(t["decoy_sources"]) & set(top_papers(r))) for t, r in zip(truths, results) if t["decoy_sources"]])


def confusion(truths, results) -> dict:
    m = [[0] * len(VERDICTS) for _ in CATEGORIES]
    for t, r in zip(truths, results):
        m[CATEGORIES.index(group(t))][VERDICTS.index(r["verdict"])] += 1
    return {"labels": {"true": CATEGORIES, "predicted": VERDICTS}, "matrix": m}


def calibration(truths, results) -> list[dict]:
    buckets = [("0-0.5", 0.0, 0.5), ("0.5-0.8", 0.5, 0.8), ("0.8-1.0", 0.8, 1.01)]
    out = []
    for name, lo, hi in buckets:
        hits = [correct(t, r) for t, r in zip(truths, results)
                if r["verdict"] in ("SINGLE_SOURCE", "MIXED_SOURCE") and lo <= r["confidence"] < hi]
        out.append({"bucket": name, "accuracy": _share(hits), "n": len(hits)})
    return out


def by_bins(truths, results, key: str, edges: list[float]) -> list[dict]:
    out = []
    for lo, hi in zip(edges, edges[1:]):
        hits = [correct(t, r) for t, r in zip(truths, results) if lo <= t[key] < hi or (hi == edges[-1] and t[key] == hi)]
        out.append({"bin": f"{lo * 100:g}-{hi * 100:g}%", "accuracy": _share(hits), "n": len(hits)})
    return out


def by_category(truths, results) -> list[dict]:
    return [{"category": c, "accuracy": _share([correct(t, r) for t, r in zip(truths, results) if group(t) == c]),
             "n": sum(group(t) == c for t in truths)} for c in CATEGORIES]


def timing(seconds: list[float]) -> dict:
    return {"mean": round(float(np.mean(seconds)), 4), "p95": round(float(np.percentile(seconds, 95)), 4),
            "total": round(float(np.sum(seconds)), 2)} if seconds else {"mean": 0.0, "p95": 0.0, "total": 0.0}
