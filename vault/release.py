"""Trustee approvals and the release relay (owner: P2). Blueprint 4.2.

A trustee app refuses approvals before release time minus RELEASE_WINDOW_MIN. Once any
THRESHOLD trustees approve a centre's variant, online centres fetch the shares and offline
centres get offline_code(). The relay never holds a centre key, so it can't open anything.

    python -m vault.release --exam GP26S1 --trustees 1,3,4 --centre 237 --variant 0 --offline
"""
import argparse
from datetime import datetime

from common import config
from vault import payload


def approve(trustee: int, exam_id: str, centres: list[int], variant: int,
            now: datetime, release_at: datetime) -> dict:
    """This trustee's approval: its shares for the listed centres, signed.
    Raises PermissionError before release_at minus RELEASE_WINDOW_MIN. Logs an "approve" entry."""
    raise NotImplementedError("P2")


def ready(approvals: list[dict], centre: int, variant: int) -> list[tuple[int, bytes]] | None:
    """THRESHOLD shares for this centre and variant, or None while too few trustees have approved."""
    raise NotImplementedError("P2")


def offline_code(approvals: list[dict], exam_id: str, centre: int, variant: int,
                 not_before_min: int) -> bytes:
    """The code for an offline centre: payload.encode with exactly THRESHOLD shares."""
    raise NotImplementedError("P2")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Approve a release and print an offline code.")
    ap.add_argument("--exam", default=config.EXAM_ID)
    ap.add_argument("--trustees", required=True, help="comma-separated trustee numbers, e.g. 1,3,4")
    ap.add_argument("--centre", type=int, required=True)
    ap.add_argument("--variant", type=int, default=0)
    ap.add_argument("--offline", action="store_true", help="print the offline code")
    args = ap.parse_args()
    now = datetime.now(config.IST)
    approvals = [approve(int(t), args.exam, [args.centre], args.variant, now, now)
                 for t in args.trustees.split(",")]
    if args.offline:
        not_before = int((now - config.EPOCH).total_seconds() // 60)
        code = offline_code(approvals, args.exam, args.centre, args.variant, not_before)
        print(f"{len(code)} bytes: {payload.to_text(code)}")
