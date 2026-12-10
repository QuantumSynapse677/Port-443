"""The benchmark's leak suite, built on trace.synth.make_leak and following CLAUDE.md section 2's leak rules."""

import numpy as np

from app.core import config
from app.modules.trace import index, synth

SHARES = [("single", 0.40), ("mixed2", 0.125), ("mixed3", 0.125), ("setter", 0.15), ("fabricated", 0.10), ("ocr", 0.10)]


def _categories(n: int, rng) -> list[str]:
    counts = {c: int(round(share * n)) for c, share in SHARES}
    counts["single"] += n - sum(counts.values())
    cats = [c for c, k in counts.items() for _ in range(k)]
    return [cats[i] for i in rng.permutation(len(cats))]


def generate_suite(n: int = 1000, seed: int = 7) -> list[dict]:
    rng = np.random.default_rng(seed)
    assignment = index.forensic()["assignment"]
    suite = []
    for i, cat in enumerate(_categories(n, rng)):
        kind = "single" if cat == "ocr" else cat
        size = int(rng.integers(config.LEAK_MIN_Q, (75 if kind == "setter" else config.LEAK_MAX_Q) + 1))
        edit, decoy = float(rng.uniform(0, config.LEAK_MAX_EDIT_FRACTION)), float(rng.uniform(0, config.LEAK_MAX_DECOY_FRACTION))
        noise = float(rng.uniform(0.03, 0.06)) if cat == "ocr" else 0.0
        text, truth = synth.make_leak(kind, rng, n=size, edit=edit, decoy=decoy, keep_order=bool(rng.random() < 0.5), ocr_noise=noise)
        truth.update(category=cat, ocr_noise=noise, decoy_sources=sorted({assignment[c] for c in truth["decoy_sources"]}))
        assert config.LEAK_MIN_Q <= truth["n"] <= config.LEAK_MAX_Q and len(truth["papers"]) <= config.LEAK_MAX_SOURCES
        assert edit <= config.LEAK_MAX_EDIT_FRACTION and decoy <= config.LEAK_MAX_DECOY_FRACTION
        suite.append({"id": i + 1, "text": text, "truth": truth})
    return suite
