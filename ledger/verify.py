"""Catch any edit made after the commitment (owner: P4). Blueprint 4.3.

    python -m ledger.verify --papers data/papers.json
"""
import argparse
from pathlib import Path

from common import config


def changed_leaves(papers_path: Path, leaves_path: Path = config.DATA / "leaves.json",
                   checkpoint_path: Path = config.DATA / "checkpoint.json") -> list[str]:
    """First check that leaves.json still hashes to the checkpoint's root. Then return
    "<centre>-<variant>" for every assignment whose current leaf differs from the committed one."""
    raise NotImplementedError("P4")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Compare the current assignments with the commitment.")
    ap.add_argument("--papers", type=Path, default=config.DATA / "papers.json")
    args = ap.parse_args()
    changed = changed_leaves(args.papers)
    print("OK: matches the commitment" if not changed else f"CHANGED since the commitment: {changed}")
