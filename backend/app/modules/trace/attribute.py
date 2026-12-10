"""Score paper, mixture and setter hypotheses by likelihood; a softmax over them gives the confidence.

P(q | H) = (1 - EPSILON) * sum over p in H of [q in p] / (|H| * 90) + EPSILON / 3000 for paper hypotheses,
P(q | S) = (1 - EPSILON) * [setter(q) = S] / 75 + EPSILON / 3000 for a setter's memory. Template numbers add
+/- log(NUMERIC_KAPPA) when they point at (or away from) the hypothesis.
"""

import itertools
import math
from collections import Counter

import numpy as np

from app.core import config
from app.modules.trace import index, settings


def item_weights(matches: list) -> np.ndarray:
    thr = settings.get("ACCEPT_THRESHOLD")
    return np.array([min(1.0, m.score / thr) * (0.5 if m.margin < 0.05 else 1.0) for m in matches])


def _mix_ok(sub: np.ndarray, w: np.ndarray) -> bool:
    """Each paper of a mixture must explain MIX_MIN_SHARE of the explained weight on its own."""
    covered = sub.sum(axis=1)
    total = w[covered > 0].sum()
    unique = ((sub == 1) & (covered[:, None] == 1)).T @ w
    return bool(total > 0 and (unique >= settings.get("MIX_MIN_SHARE") * total).all())


def _numeric_term(centres: set, numeric: list[tuple[set, bool]], log_kappa: float) -> float:
    score = 0.0
    for nc, default in numeric:
        if nc & centres:
            score += log_kappa
        elif nc or default:
            score -= log_kappa
    return score


def _paper_hypotheses(qids, w, numeric) -> list[dict]:
    f = index.forensic()
    eps, pen, log_kappa = settings.get("EPSILON"), settings.get("COMPLEXITY_PENALTY"), math.log(settings.get("NUMERIC_KAPPA"))
    cov = Counter()
    for i, q in enumerate(qids):
        for p in f["q_papers"].get(q, ()):
            cov[p] += w[i]
    top = [p for p, _ in sorted(cov.items(), key=lambda kv: (-kv[1], kv[0]))[:settings.get("TOP_SINGLE")]]
    if not top:
        return []
    M = np.array([[q in f["paper_sets"][p] for p in top] for q in qids], dtype=float)
    combos = [(k,) for k in range(len(top))]
    combos += list(itertools.combinations(range(min(settings.get("TOP_PAIR"), len(top))), 2))
    combos += list(itertools.combinations(range(min(settings.get("TOP_TRIPLE"), len(top))), 3))
    out = []
    for h in combos:
        sub = M[:, h]
        if len(h) > 1 and not _mix_ok(sub, w):
            continue
        prob = (1 - eps) * sub.sum(axis=1) / (len(h) * config.PAPER_SIZE) + eps / config.N_QUESTIONS
        pids = [top[k] for k in h]
        centres = {f["paper_centre"][p] for p in pids}
        log_l = float((w * np.log(prob)).sum()) - pen * (len(h) - 1) + _numeric_term(centres, numeric, log_kappa)
        out.append({"papers": pids, "centres": sorted(centres), "log_score": log_l,
                    "explained": int((sub.sum(axis=1) > 0).sum()), "setter": None})
    return out


def _setter_hypotheses(qids, w, numeric) -> list[dict]:
    by_id = index.bank_data()["by_id"]
    eps, pen, log_kappa = settings.get("EPSILON"), settings.get("COMPLEXITY_PENALTY"), math.log(settings.get("NUMERIC_KAPPA"))
    setters = np.array([by_id[q]["setter_id"] for q in qids])
    out = []
    for s, count in Counter(setters.tolist()).items():
        if count < 3:
            continue
        mine = (setters == s).astype(float)
        prob = (1 - eps) * mine / config.ITEMS_PER_SETTER + eps / config.N_QUESTIONS
        bonus = sum(log_kappa if default else (-log_kappa if nc else 0.0) for nc, default in numeric)
        out.append({"papers": [], "centres": [], "log_score": float((w * np.log(prob)).sum()) - pen + bonus,
                    "explained": int(mine.sum()), "setter": s})
    return out


def attribute(matches: list, evidence: dict) -> list[dict]:
    """Ranked hypotheses (best first) with softmax confidences."""
    if not matches:
        return []
    qids, w = [m.qid for m in matches], item_weights(matches)
    numeric = [(set(evidence[m.item_index]["numeric_centres"]), evidence[m.item_index]["default_match"]) for m in matches
               if index.bank_data()["by_id"][m.qid]["template"]]
    hyps = _paper_hypotheses(qids, w, numeric) + _setter_hypotheses(qids, w, numeric)
    if not hyps:
        return []
    scores = np.array([h["log_score"] for h in hyps])
    conf = np.exp(scores - scores.max())
    conf /= conf.sum()
    for h, c in zip(hyps, conf):
        h["confidence"] = float(c)
    return sorted(hyps, key=lambda h: -h["log_score"])
