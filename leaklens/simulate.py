"""Leak simulator and calibration (owner: P3). Blueprint 4.4.

    python -m leaklens.simulate --n 1000
"""
import argparse
import json
import random

from common import config
from common.schemas import Item, Papers


def make_leak(kind: str, bank: list[Item], papers: Papers, k: int, noise: float,
              filler: int, rng: random.Random) -> tuple[str, dict]:
    """kind: centre | booklet | setter | mixture | fabricated | guess_paper.
    Take k questions from the source, apply noise (typos, dropped words, option shuffles,
    changed numbers) and add `filler` questions from outside the bank.
    Returns (leak text, ground truth)."""
    raise NotImplementedError("P3")


def evaluate(n: int, bank: list[Item], papers: Papers, seed: int = 0) -> dict:
    """Run n simulated leaks through attribute(). Returns top-1 accuracy by k, calibration bins
    (stated confidence vs how often it was right) and false accusations at >= 0.9 confidence."""
    raise NotImplementedError("P3")


if __name__ == "__main__":
    from forge.bank import load_bank

    ap = argparse.ArgumentParser(description="Measure LeakLens on simulated leaks.")
    ap.add_argument("--n", type=int, default=1000)
    args = ap.parse_args()
    papers = json.loads((config.DATA / "papers.json").read_text(encoding="utf-8"))
    print(json.dumps(evaluate(args.n, load_bank(), papers), indent=2))
