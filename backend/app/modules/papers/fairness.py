"""Rasch (1PL) fairness maths, vectorised with numpy: P(correct) = sigma(theta - b)."""

import numpy as np

from app.core import config

THETAS = np.array(config.FAIRNESS_THETAS, dtype=float)
CURVE_THETAS = np.round(np.arange(-3.0, 3.0001, 0.25), 2)


def sigma(x):
    return 1.0 / (1.0 + np.exp(-x))


def prob_matrix(b, thetas=THETAS) -> np.ndarray:
    """P[q, k] = probability that a student of ability thetas[k] answers question q correctly."""
    return sigma(np.asarray(thetas, dtype=float)[None, :] - np.asarray(b, dtype=float)[:, None])


def targets(P: np.ndarray, topic: np.ndarray) -> np.ndarray:
    """target(theta_k) = sum over topics of PER_TOPIC x (mean P over that topic's questions)."""
    return sum(config.PER_TOPIC * P[topic == t].mean(axis=0) for t in np.unique(topic))


def expected_scores(P: np.ndarray, papers: list) -> np.ndarray:
    """E[p, k] = expected score of paper p at ability thetas[k]."""
    return np.stack([P[np.asarray(idx)].sum(axis=0) for idx in papers])
