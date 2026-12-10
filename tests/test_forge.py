"""Forge contract (P1). Fails until forge.assemble and forge.metrics are implemented."""
import random
from collections import Counter

from common import config
from forge.assemble import assemble
from forge.metrics import fairness_metrics


def metadata_bank(seed: int = 1) -> list[dict]:
    """3,000 items with the real topic and setter structure; the text doesn't matter here."""
    rng = random.Random(seed)
    return [{"id": f"Q{s * config.ITEMS_PER_SETTER + k:04d}", "topic": s // config.SETTERS_PER_TOPIC,
             "setter": s, "b": rng.gauss(0, 1), "a": rng.uniform(0.7, 1.8),
             "stem": f"stem {s}-{k}", "options": ["A", "B", "C", "D"], "answer": 0}
            for s in range(config.N_SETTERS) for k in range(config.ITEMS_PER_SETTER)]


def test_every_paper_obeys_the_fixed_conditions():
    bank = metadata_bank()
    by_id = {i["id"]: i for i in bank}
    papers = assemble(bank, n_centres=50, variants=2, seed="test")
    assert len(papers["centres"]) == 50
    for centre in papers["centres"]:
        assert len(bytes.fromhex(centre["k_fp"])) == 32
        primary, backup = (set(v["items"]) for v in centre["variants"])
        assert not primary & backup, "the backup must share no items with the primary"
        for variant in centre["variants"]:
            items = [by_id[i] for i in variant["items"]]
            assert len(set(variant["items"])) == len(items) == config.ITEMS_PER_PAPER
            assert Counter(i["topic"] for i in items) == {t: config.PER_TOPIC for t in range(config.N_TOPICS)}
            assert max(Counter(i["setter"] for i in items).values()) <= config.SETTER_TARGET


def test_papers_are_fair_and_reproducible():
    bank = metadata_bank()
    papers = assemble(bank, n_centres=50, variants=2, seed="test")
    assert papers == assemble(bank, n_centres=50, variants=2, seed="test")
    metrics = fairness_metrics(papers, bank)
    assert metrics["tcc_max_dev"] <= config.TCC_TOLERANCE
    assert metrics["max_per_setter"] <= config.SETTER_TARGET
