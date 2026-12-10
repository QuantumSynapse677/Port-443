"""Fairness and distinctness metrics (owner: P1). Blueprint 4.1."""
import math

from common.schemas import Item, Papers


def expected_score(items: list[Item], theta: float) -> float:
    """2PL expected score: the sum over items of 1 / (1 + e^(-a (theta - b)))."""
    return sum(1 / (1 + math.exp(-i["a"] * (theta - i["b"]))) for i in items)


def fairness_metrics(papers: Papers, bank: list[Item]) -> dict:
    """Keys the HQ page and the tests read:
    tcc_max_dev             largest |expected score - target| over all papers and TCC_THETAS,
                            where target(theta) = ITEMS_PER_PAPER * mean item P(theta) over the bank
    score_mean, score_sd    expected score at theta = 0 across primary papers
    max_per_setter          most items any setter has in any one paper
    exposure_max            most papers any item appears in, per variant set
    overlap_mean, overlap_max   items shared between pairs of primary papers"""
    raise NotImplementedError("P1: overlap is X @ X.T on a centres x items 0/1 matrix")
