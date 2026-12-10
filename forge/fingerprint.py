"""Booklet fingerprints: each booklet's own question and option order (owner: P1). Blueprint 4.1.

The order comes from HMAC-SHA256(k_fp, booklet || item id). k_fp is the centre's secret key
(in papers.json at HQ and inside the centre's package), so LeakLens can recompute any
booklet's layout and nobody without the key can forge another booklet's.
"""


def booklet_layout(k_fp: bytes, booklet: int, item_ids: list[str]) -> tuple[list[str], dict[str, list[int]]]:
    """item_ids arrive grouped by topic, PER_TOPIC per topic, as assemble writes them.
    Returns (question order, shuffled only within each topic block;
             option permutation per item id, e.g. [2, 0, 3, 1] = printed option A is canonical option 2)."""
    raise NotImplementedError("P1: HMAC-driven Fisher-Yates within each topic block and over the 4 options")
