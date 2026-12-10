"""Paper assembly: stratified picking, fairness repair, overlap repair. Deterministic for a given seed.

No constraint is ever relaxed: a paper that cannot meet them is restarted (at most 5 times), then
generation fails with diagnostics.
"""

import time
from collections import Counter

import numpy as np

from app.core import config
from app.core.crypto import hmac256
from app.modules.papers import fairness

N_STRATA = 9
FAIR_BAND = 0.2
MAX_REPAIR_STEPS = 400
MAX_RESTARTS = 5


def caps_ok(counts: np.ndarray) -> bool:
    """Setter caps on the sorted counts: top1 <= 6, top1+top2 <= 10, top1+top2+top3 <= 14."""
    top = np.sort(counts)[::-1][:3]
    return (top[0] <= config.MAX_PER_SETTER_IN_PAPER and top[0] + top[1] <= config.MAX_PAIR_SETTER_IN_PAPER
            and top.sum() <= config.MAX_TRIPLE_SETTER_IN_PAPER)


class Pool:
    """The eligible questions as arrays, with per-topic difficulty strata."""

    def __init__(self, questions: list[dict]):
        self.qids = [q["id"] for q in questions]
        self.topic = np.array([q["topic"] for q in questions])
        setters = sorted({q["setter_id"] for q in questions})
        self.setter = np.array([setters.index(q["setter_id"]) for q in questions])
        self.n_setters = len(setters)
        self.b = np.array([q["difficulty_b"] for q in questions], dtype=float)
        self.P = fairness.prob_matrix(self.b)
        self.target = fairness.targets(self.P, self.topic)
        num = np.array([int(q[1:]) for q in self.qids])
        self.stratum = np.zeros(len(questions), int)
        self.strata: dict[tuple[int, int], np.ndarray] = {}
        for t in range(config.N_TOPICS):
            idx = np.flatnonzero(self.topic == t)
            order = idx[np.lexsort((num[idx], self.b[idx]))]
            for s, part in enumerate(np.array_split(order, N_STRATA)):
                self.strata[(t, s)] = part
                self.stratum[part] = s
        self.near = {(t, s): np.concatenate([self.strata[(t, x)] for x in (s - 1, s, s + 1) if 0 <= x < N_STRATA])
                     for (t, s) in self.strata}


class Builder:
    def __init__(self, pool: Pool, rng: np.random.Generator):
        self.pool, self.rng = pool, rng
        self.exposure = np.zeros(len(pool.qids), int)
        self.papers_of: list[list[int]] = [[] for _ in pool.qids]
        self.papers: list[np.ndarray] = []
        self.restarts = 0
        self.timings = Counter()

    def pick(self):
        """One question per (topic, stratum), least exposed first, keeping the setter caps."""
        p, chosen, counts = self.pool, [], np.zeros(self.pool.n_setters, int)
        for t in range(config.N_TOPICS):
            for s in range(N_STRATA):
                cand = p.strata[(t, s)]
                for q in cand[np.lexsort((self.rng.random(len(cand)), self.exposure[cand]))]:
                    if self.exposure[q] >= config.MAX_QUESTION_EXPOSURE:
                        break
                    counts[p.setter[q]] += 1
                    if caps_ok(counts):
                        chosen.append(q)
                        break
                    counts[p.setter[q]] -= 1
                else:
                    return None
                if len(chosen) != t * N_STRATA + s + 1:
                    return None
        return np.array(chosen), counts

    def repair_fairness(self, paper: np.ndarray, counts: np.ndarray) -> bool:
        """Best single swaps (same topic, same or adjacent stratum) until every theta is within the band."""
        p = self.pool
        slots = np.concatenate([np.full(len(p.near[(p.topic[q], p.stratum[q])]), i) for i, q in enumerate(paper)])
        cands = np.concatenate([p.near[(p.topic[q], p.stratum[q])] for q in paper])
        in_paper = np.zeros(len(p.qids), bool)
        in_paper[paper] = True
        for _ in range(MAX_REPAIR_STEPS):
            dev = p.P[paper].sum(axis=0) - p.target
            if np.abs(dev).max() <= FAIR_BAND:
                return True
            score = np.abs(dev + p.P[cands] - p.P[paper[slots]]).sum(axis=1)
            ok = ~in_paper[cands] & (self.exposure[cands] < config.MAX_QUESTION_EXPOSURE) & (score < np.abs(dev).sum() - 1e-12)
            for j in np.flatnonzero(ok)[np.argsort(score[ok], kind="stable")][:50]:
                i, new, old = slots[j], cands[j], paper[slots[j]]
                counts[p.setter[old]] -= 1
                counts[p.setter[new]] += 1
                if caps_ok(counts):
                    paper[i], in_paper[old], in_paper[new] = new, False, True
                    break
                counts[p.setter[new]] -= 1
                counts[p.setter[old]] += 1
            else:
                return False
        return bool(np.abs(p.P[paper].sum(axis=0) - p.target).max() <= FAIR_BAND)

    def _shares(self, paper: np.ndarray) -> Counter:
        shares = Counter()
        for q in paper:
            shares.update(self.papers_of[q])
        return shares

    def _swap_shared(self, paper: np.ndarray, counts: np.ndarray, other: set, shares: Counter) -> bool:
        """Swap one question shared with `other` for a same-stratum one that keeps caps, fairness and overlaps."""
        p = self.pool
        dev = p.P[paper].sum(axis=0) - p.target
        members = set(paper.tolist())
        for i, q in enumerate(paper):
            if q not in other:
                continue
            q_papers = set(self.papers_of[q])
            for c in sorted(p.strata[(p.topic[q], p.stratum[q])], key=lambda x: self.exposure[x]):
                if c in members or self.exposure[c] >= config.MAX_QUESTION_EXPOSURE:
                    continue
                if any(shares[x] + 1 > config.MAX_PAPER_OVERLAP for x in self.papers_of[c] if x not in q_papers):
                    continue
                if np.abs(dev + p.P[c] - p.P[q]).max() > FAIR_BAND:
                    continue
                counts[p.setter[q]] -= 1
                counts[p.setter[c]] += 1
                if caps_ok(counts):
                    paper[i] = c
                    return True
                counts[p.setter[c]] -= 1
                counts[p.setter[q]] += 1
        return False

    def repair_overlap(self, paper: np.ndarray, counts: np.ndarray) -> bool:
        for _ in range(500):
            shares = self._shares(paper)
            bad = sorted(x for x, k in shares.items() if k > config.MAX_PAPER_OVERLAP)
            if not bad:
                return True
            if not self._swap_shared(paper, counts, set(self.papers[bad[0]].tolist()), shares):
                return False
        return False

    def build_paper(self) -> None:
        for attempt in range(MAX_RESTARTS + 1):
            t0 = time.perf_counter()
            picked = self.pick()
            t1 = time.perf_counter()
            ok = picked is not None and self.repair_fairness(*picked)
            t2 = time.perf_counter()
            ok = ok and self.repair_overlap(*picked)
            self.timings.update(pick=t1 - t0, fairness=t2 - t1, overlap=time.perf_counter() - t2)
            if ok:
                paper = picked[0]
                self.exposure[paper] += 1
                for q in paper:
                    self.papers_of[q].append(len(self.papers))
                self.papers.append(paper.copy())
                return
            self.restarts += 1
        raise RuntimeError(f"paper {len(self.papers) + 1} failed after {MAX_RESTARTS} restarts; "
                           f"max exposure {int(self.exposure.max())}, papers built {len(self.papers)}")


def selection_rng(seed: bytes) -> np.random.Generator:
    return np.random.default_rng(int.from_bytes(hmac256(seed, "paper-gen")[:16], "big"))


def generate(questions: list[dict], seed: bytes, n_papers: int = config.N_CENTRES) -> dict:
    """{papers: {pid: [qids sorted by topic then id]}, restarts, timings}. Same seed and bank -> identical output."""
    pool = Pool(questions)
    builder = Builder(pool, selection_rng(seed))
    for _ in range(n_papers):
        builder.build_paper()
    papers = {}
    for n, paper in enumerate(builder.papers, start=1):
        papers[f"P{n:04d}"] = [pool.qids[q] for q in sorted(paper, key=lambda q: (pool.topic[q], pool.qids[q]))]
    return {"papers": papers, "restarts": builder.restarts,
            "timings": {k: round(v, 2) for k, v in builder.timings.items()}}


def assign(seed: bytes, paper_ids: list[str]) -> dict[int, str]:
    """Deterministic Fisher-Yates shuffle keyed by hmac256(seed, 'assignment'): centre c gets perm[c - 1]."""
    key = hmac256(seed, "assignment")
    perm = list(paper_ids)
    for i in range(len(perm) - 1, 0, -1):
        j = int.from_bytes(hmac256(key, f"assign|{i}")[:8], "big") % (i + 1)
        perm[i], perm[j] = perm[j], perm[i]
    return {c: perm[c - 1] for c in range(1, len(perm) + 1)}
