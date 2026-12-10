"""LeakLens contract (P3). Builds its own toy bank and papers, so it doesn't wait for Forge."""
import random

from leaklens.attribute import attribute
from leaklens.report import verbal


def test_verbal_scale():
    assert verbal(0.97) == "almost certain"
    assert verbal(0.5) == "roughly even chance"
    assert verbal(0.01) == "almost no chance"


def test_five_exact_questions_point_to_their_centre():
    rng = random.Random(3)
    bank = [{"id": f"Q{i:04d}", "topic": i // 300, "setter": i // 75, "b": 0.0, "a": 1.0,
             "stem": " ".join(f"w{rng.randrange(5000)}" for _ in range(12)),
             "options": [f"o{rng.randrange(5000)}" for _ in range(4)], "answer": 0}
            for i in range(3000)]
    ids = [item["id"] for item in bank]
    papers = {"exam_id": "T", "seed": "t", "centres": [
        {"centre": c, "k_fp": "00" * 32, "variants": [{"v": 0, "items": rng.sample(ids, 90)}]}
        for c in range(60)]}
    by_id = {item["id"]: item for item in bank}
    source = papers["centres"][17]["variants"][0]["items"][:5]
    leak = "\n".join(f"{n}. {by_id[i]['stem']}" for n, i in enumerate(source, 1))
    top = attribute(leak, bank, papers)["hypotheses"][0]
    assert top["kind"] in ("centre", "booklet") and top["id"] == 17 and top["p"] >= 0.9
