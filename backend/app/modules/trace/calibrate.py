"""Pick the match acceptance threshold that maximises F1 on synthetic positives and negatives.
CLI: python -m app.modules.trace.calibrate --n 400 --seed 3 (from backend/). Writes data/trace_calibration.json."""

import argparse
import json

import numpy as np

from app.core import config
from app.modules.trace import index, match, settings, synth
from app.modules.trace.parse import Item


def _best_scores(stems: list[str]) -> np.ndarray:
    """The combined score of the best candidate for each stem (threshold 0 so nothing is cut)."""
    import os

    old = os.environ.get("GHOST_TRACE_ACCEPT_THRESHOLD")
    os.environ["GHOST_TRACE_ACCEPT_THRESHOLD"] = "0"
    try:
        return np.array([m.score for m in match.match_items([Item(i, None, s) for i, s in enumerate(stems)])])
    finally:
        if old is None:
            os.environ.pop("GHOST_TRACE_ACCEPT_THRESHOLD")
        else:
            os.environ["GHOST_TRACE_ACCEPT_THRESHOLD"] = old


def calibrate(n: int = 400, seed: int = 3) -> dict:
    rng = np.random.default_rng(seed)
    qs = index.bank_data()["questions"]
    picks = rng.choice(len(qs), n, replace=False)
    positives = [synth.add_ocr_noise(synth.edit_words(qs[i]["text"], float(rng.uniform(0, 0.10)), rng), 0.02, rng) for i in picks[: n // 2]]
    negatives = [synth.invented(rng)[0] for _ in range(n // 4)]
    negatives += [synth.edit_words(qs[i]["text"], float(rng.uniform(0.35, 0.6)), rng) for i in picks[n // 2: n // 2 + n // 4]]
    pos, neg = _best_scores(positives), _best_scores(negatives)
    best = {"f1": -1.0}
    for t in np.round(np.arange(0.30, 0.91, 0.01), 2):
        tp, fp, fn = (pos >= t).sum(), (neg >= t).sum(), (pos < t).sum()
        precision, recall = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
        f1 = 2 * precision * recall / max(precision + recall, 1e-9)
        if f1 > best["f1"]:
            best = {"f1": float(f1), "threshold": float(t), "precision": float(precision), "recall": float(recall)}
    out = {**best, "n": n, "seed": seed, "embeddings": index.model() is not None}
    (config.DATA_DIR / "trace_calibration.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n", type=int, default=400)
    parser.add_argument("--seed", type=int, default=3)
    args = parser.parse_args()
    print(json.dumps(calibrate(args.n, args.seed), indent=1), "| default was", settings.DEFAULTS["ACCEPT_THRESHOLD"])
