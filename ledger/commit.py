"""Commit the bank and the paper assignments before the exam (owner: P4). Blueprint 4.3.

bank leaf       = "<item id>|<salt>|<canonical item JSON>"   (salts stay secret)
assignment leaf = "<exam id>|<centre>|<variant>|<SHA-256 of the item ids joined by ','>|<SHA-256 of k_fp>"
Writes data/leaves.json and a signed data/checkpoint.json, and appends a "commit" ledger entry.
Packages are logged later as "package" entries, because each package carries its Merkle proof.

    python -m ledger.commit --bank data/bank.json --papers data/papers.json
"""
import argparse
from pathlib import Path

from common import config


def commit(bank_path: Path, papers_path: Path) -> dict:
    """Return the checkpoint: {"size", "bank_root", "assignment_root", "ts", "sig"}."""
    raise NotImplementedError("P4")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Commit the bank and the assignments.")
    ap.add_argument("--bank", type=Path, default=config.DATA / "bank.json")
    ap.add_argument("--papers", type=Path, default=config.DATA / "papers.json")
    args = ap.parse_args()
    print(commit(args.bank, args.papers))
