"""Leak attribution with uncertainty (owner: P3). Blueprint 4.4.

Hypotheses: centre (or booklet), setter, bank-wide insider, two-source mixture, fabricated.
P(question j | centre c) = (1 - phi) * sum(Q[j, i] for i in paper c) / 90 + phi * u_j,
averaged over phi in {0.05, 0.2, 0.5, 0.8} so padded guess papers still work.
Timing alibi: a centre can't be the source of a leak seen before its release in the ledger.
Stage rule: 4+ items from one setter can't come from a single paper (max 3), so setter stage.

    python -m leaklens.attribute --leak samples/telegram_leak.txt
"""
import argparse
import json
from pathlib import Path

from common import config
from common.schemas import Item, LeakReport, LedgerEntry, Papers


def attribute(leak_text: str, bank: list[Item], papers: Papers,
              ledger: list[LedgerEntry] | None = None, first_seen: str | None = None) -> LeakReport:
    raise NotImplementedError("P3")


if __name__ == "__main__":
    from forge.bank import load_bank
    from leaklens.report import render
    from ledger.log import LEDGER, read

    ap = argparse.ArgumentParser(description="Attribute a leaked text.")
    ap.add_argument("--leak", type=Path, required=True)
    ap.add_argument("--first-seen", help="ISO time the leak was first seen")
    args = ap.parse_args()
    papers = json.loads((config.DATA / "papers.json").read_text(encoding="utf-8"))
    ledger = read() if LEDGER.exists() else None
    report = attribute(args.leak.read_text(encoding="utf-8"), load_bank(), papers, ledger, args.first_seen)
    print(render(report))
