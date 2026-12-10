"""Match leaked questions to the bank (owner: P3). Blueprint 4.4."""
from common.schemas import Item


def match(leaked: list[dict], bank: list[Item]) -> tuple["numpy.ndarray", list[list[int] | None]]:
    """Return (Q, perms).
    Q[j, i]  probability that leaked question j is bank item i: character 3-5-gram TF-IDF cosine
             plus rapidfuzz token_set_ratio, calibrated on simulator data. A row of near-zeros
             means the question is unmatched (fabricated, or not from our bank).
    perms[j] option order relative to the canonical options, or None if options are missing or altered."""
    raise NotImplementedError("P3")
