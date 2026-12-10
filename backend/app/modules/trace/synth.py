"""Synthetic leaks for tests, calibration and the M7 benchmark: single, mixed2, mixed3, setter and fabricated,
with word edits, decoys (half invented, half real questions from a non-source paper) and OCR noise."""

import numpy as np

from app.modules.bank import service as bank
from app.modules.trace import index

SYNONYMS = {"which": "what", "statement": "claim", "correct": "right", "true": "accurate", "typical": "common",
            "uses": "employs", "following": "listed", "best": "most suitable", "describes": "explains",
            "about": "regarding", "system": "platform", "needs": "requires", "team": "group", "engineer": "developer",
            "many": "several", "number": "count", "what": "which", "property": "feature", "task": "job",
            "average": "mean", "total": "overall", "find": "work out", "compute": "calculate", "each": "every"}
OCR_SWAPS = {"m": "rn", "l": "1", "1": "l", "O": "0", "0": "O", "e": "c", "c": "e"}
TOPICS = {
    "cooking": ["a sourdough starter", "risotto", "tempered chocolate", "a bechamel sauce", "pickling brine", "a tandoor oven",
                "caramelised onions", "proofing dough", "a pressure cooker", "fermented idli batter"],
    "astronomy": ["a red giant", "the Kuiper belt", "a lunar eclipse", "Saturn's rings", "a pulsar", "the Andromeda galaxy",
                  "a meteor shower", "a solar flare", "a comet's tail", "the Milky Way's core"],
    "sports": ["a cricket googly", "the offside rule", "a marathon taper", "a volleyball libero", "a chess opening",
               "a tennis tiebreak", "a kabaddi raid", "a relay baton exchange", "a hockey penalty corner", "a badminton smash"],
    "history": ["the Mauryan empire", "the printing press", "the Silk Road", "the Battle of Plassey", "the Harappan cities",
                "the Magna Carta", "the Vijayanagara kingdom", "the Industrial Revolution", "the salt march", "the Chola navy"],
}
INVENTED_FRAMES = [
    "Which feature best characterises {x} according to most enthusiasts?",
    "Why do experts consider {x} important when thinking about {y}?",
    "What usually happens to {x} when {y} becomes part of the picture?",
    "Which specialist would most likely study {x} alongside {y}?",
    "How did {x} change the way people talked about {y}?",
    "Where would a curious visitor most likely learn about {x}?",
    "Which description of {x} would a guidebook most likely give?",
    "What is the most common misconception about {x}?",
]


def _pick(rng, items):
    return items[int(rng.integers(len(items)))]


def invented(rng) -> tuple[str, list[str]]:
    topic = _pick(rng, list(TOPICS))
    x, y = rng.choice(TOPICS[topic], 2, replace=False)
    stem = _pick(rng, INVENTED_FRAMES).format(x=x, y=y)
    others = [w for t in TOPICS.values() for w in t]
    return stem[0].upper() + stem[1:], [o[0].upper() + o[1:] for o in rng.choice(others, 4, replace=False)]


def render_question(qid: str, centre: int | None) -> tuple[str, list[str]]:
    """A bank question as a centre printed it (its numbers), or with the setter's defaults when centre is None."""
    q = index.bank_data()["by_id"][qid]
    values = index.forensic()["variants"].get(qid, {}).get(centre, {}) if centre is not None else {}
    r = bank.render_with_values(q, values)
    return r["text"], r["options"]


def edit_words(text: str, rate: float, rng) -> str:
    """Change round(rate x words) words by a synonym swap, a deletion or an adjacent-letter typo; numbers are never edited."""
    words = text.split()
    k = round(rate * len(words))
    editable = [i for i, w in enumerate(words) if not any(ch.isdigit() for ch in w) and len(w) > 2]
    for i in sorted(rng.choice(editable, min(k, len(editable)), replace=False), reverse=True):
        w, op = words[i], int(rng.integers(3))
        core = w.lower().strip(".,?;:")
        if op == 0 and core in SYNONYMS:
            words[i] = SYNONYMS[core]
        elif op == 1:
            del words[i]
        else:
            j = int(rng.integers(len(w) - 1))
            words[i] = w[:j] + w[j + 1] + w[j] + w[j + 2:]
    return " ".join(words)


def add_ocr_noise(text: str, rate: float, rng) -> str:
    return "".join(OCR_SWAPS[ch] if ch in OCR_SWAPS and rng.random() < rate else ch for ch in text)


def render_text(items: list[tuple[str, list[str]]]) -> str:
    lines = []
    for n, (stem, options) in enumerate(items, start=1):
        lines.append(f"{n}. {stem}")
        lines += [f"({'abcd'[k]}) {o}" for k, o in enumerate(options)]
    return "\n".join(lines)


def _sources(kind: str, n: int, rng) -> tuple[list[tuple[str, int | None]], dict]:
    f = index.forensic()
    if kind == "setter":
        setter = _pick(rng, sorted({q["setter_id"] for q in index.bank_data()["questions"]}))
        mine = [q["id"] for q in index.bank_data()["questions"] if q["setter_id"] == setter]
        pick = sorted(rng.choice(mine, min(n, len(mine)), replace=False))
        return [(q, None) for q in pick], {"papers": [], "centres": [], "setter": setter}
    k = {"single": 1, "mixed2": 2, "mixed3": 3}[kind]
    centres = [int(c) for c in rng.choice(np.arange(1, 501), k, replace=False)]
    sizes = np.full(k, 5) + rng.multinomial(n - 5 * k, [1 / k] * k)
    chosen, used = [], set()
    for c, size in zip(centres, sizes):
        pool = [q for q in f["papers"][f["assignment"][c]] if q not in used]
        idx = sorted(rng.choice(len(pool), min(int(size), len(pool)), replace=False))
        chosen += [(pool[i], c) for i in idx]
        used.update(pool[i] for i in idx)
    return chosen, {"papers": [f["assignment"][c] for c in centres], "centres": centres, "setter": None}


def make_leak(kind: str, rng, n: int | None = None, edit: float = 0.0, decoy: float = 0.0,
              keep_order: bool = True, ocr_noise: float = 0.0) -> tuple[str, dict]:
    """(leak text, truth). truth = {kind, papers, centres, setter, n, edit, decoy, order_kept, decoy_sources}."""
    if n is None:
        n = int(rng.integers(20, 76 if kind == "setter" else 91))
    if kind == "fabricated":
        sources, truth = [], {"papers": [], "centres": [], "setter": None}
        items = [invented(rng) for _ in range(n)]
    else:
        sources, truth = _sources(kind, n, rng)
        items = [render_question(q, c) for q, c in sources]
    decoy_sources = []
    k = round(decoy * len(items))
    if k:
        f = index.forensic()
        other = int(_pick(rng, [c for c in range(1, 501) if c not in truth["centres"]]))
        pool = [q for q in f["papers"][f["assignment"][other]] if q not in {s for s, _ in sources}]
        for j, pos in enumerate(rng.choice(len(items), k, replace=False)):
            if j % 2 == 0:
                items[pos] = invented(rng)
            else:
                items[pos] = render_question(_pick(rng, pool), other)
                decoy_sources.append(other)
    items = [(edit_words(s, edit, rng) if edit else s, o) for s, o in items]
    if not keep_order:
        items = [items[i] for i in rng.permutation(len(items))]
    text = render_text(items)
    if ocr_noise:
        text = add_ocr_noise(text, ocr_noise, rng)
    truth.update(kind=kind, n=len(items), edit=edit, decoy=decoy, order_kept=keep_order, decoy_sources=sorted(set(decoy_sources)))
    return text, truth
