"""Question bank (owner: P1). Blueprint 4.1.

Writes data/bank.json: 3,000 items = 10 topics x 300, with 4 setters per topic x 75 each.
Source "medmcqa": 10 MedMCQA subjects with at least 300 questions (check the dataset card's licence).
Source "synthetic": template questions, plan B if the download fails.

    python -m forge.bank --source medmcqa --out data/bank.json
"""
import argparse
import json
from pathlib import Path

from common import config
from common.schemas import Item

BANK = config.DATA / "bank.json"


def build_bank(source: str = "medmcqa", seed: int = 7) -> list[Item]:
    """Return 3,000 items: id Q0000-Q2999, topic 0-9, setter 0-39 with setter // 4 == topic,
    synthetic IRT values b ~ N(0, 1) and a ~ U(0.7, 1.8), stem, 4 options and the answer index."""
    raise NotImplementedError("P1: build from MedMCQA, or from templates as plan B")


def load_bank(path: Path = BANK) -> list[Item]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Build the question bank.")
    ap.add_argument("--source", choices=["medmcqa", "synthetic"], default="medmcqa")
    ap.add_argument("--out", type=Path, default=BANK)
    args = ap.parse_args()
    bank = build_bank(args.source)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(bank, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {len(bank)} items to {args.out}")
