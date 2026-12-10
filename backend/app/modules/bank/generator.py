"""Builds the 3,000-question synthetic bank. The same seed always gives byte-identical data/bank.json.

Only numpy.random.default_rng(seed) drives the choices (Faker is seeded from it too).
"""

import json
import re
import time

import numpy as np

from app.core import config
from app.modules.bank import templates
from app.modules.bank.topics import FRAMES, SCENARIOS, TOPICS

MAX_COSINE = 0.85
PER_SETTER_TOPIC = 25          # 40 setters x 3 topics x 25 = 3,000
TEMPLATES_PER_SETTER_TOPIC = 5  # 12 setters per topic x 5 = 60 templates per topic
MAX_ROUNDS = 50


def setter_topics(s: int) -> list[int]:
    """The three topics setter s (1-40) writes for."""
    return [(s - 1) % 10, (s + 2) % 10, (s + 6) % 10]


def normalise_stem(text: str) -> str:
    """Lowercase, numbers -> <num>, punctuation removed, spaces collapsed."""
    s = re.sub(r"\d+(?:\.\d+)?", "\0", text.lower())
    s = re.sub(r"[^\w\s\0]", " ", s).replace("\0", " <num> ")
    return " ".join(s.split())


def find_offenders(stems: list[str]) -> tuple[set[int], float]:
    """Indices to regenerate (duplicates, or the later stem of any pair above MAX_COSINE) and the max cosine."""
    from sklearn.feature_extraction.text import TfidfVectorizer  # heavy: imported on use

    norm = [normalise_stem(s) for s in stems]
    first: dict[str, int] = {}
    offenders = {i for i, s in enumerate(norm) if first.setdefault(s, i) != i}
    x = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True).fit_transform(norm)
    sim = (x @ x.T).tocoo()  # one sparse product
    off = sim.row != sim.col
    hot = off & (sim.data > MAX_COSINE)
    offenders |= {int(max(r, c)) for r, c in zip(sim.row[hot], sim.col[hot])}
    return offenders, float(sim.data[off].max()) if off.any() else 0.0


# --- concepts and conceptual questions ---------------------------------------

def _concepts(topic: int) -> list[dict]:
    out = []
    for c in TOPICS[topic]["concepts"]:
        name, definition, use, statements = c[:4]
        fams = set((c[4] if len(c) > 4 else name).split())
        out.append({"name": name, "def": definition, "use": use, "fams": fams,
                    "stm": [s.split(":", 1)[-1].strip() for s in statements],
                    "cost": [s[5:].strip() for s in statements if s.startswith("cost:")],
                    "effect": [s[7:].strip() for s in statements if s.startswith("effect:")]})
    return out


CONCEPTS = [_concepts(t) for t in range(len(TOPICS))]


def _pick(rng, items: list):
    return items[int(rng.integers(len(items)))]


def _cap(s: str) -> str:
    return s[0].upper() + s[1:]


def _title(name: str) -> str:
    for art in ("a ", "an ", "the "):
        if name.startswith(art):
            return _cap(name[len(art):])
    return _cap(name)


def _facts(c: dict) -> list[str]:
    """Every fact of a concept as a verb phrase."""
    return ["is " + c["def"]] + (["is typically used for " + c["use"]] if c["use"] else []) + c["stm"]


def _others(rng, topic: int, c: dict, field: str, n: int = 3) -> list[dict] | None:
    """n random concepts outside c's families that have a non-empty `field`."""
    pool = [o for o in CONCEPTS[topic] if not (o["fams"] & c["fams"]) and o[field]]
    if len(pool) < n:
        return None
    return [pool[int(i)] for i in rng.choice(len(pool), n, replace=False)]


def _frame_parts(rng, topic: int, c: dict, frame: str):
    """(correct option, three wrong options, extra format fields) for one frame, or None if it does not fit."""
    it = lambda s: f"It {s}."  # noqa: E731
    if frame in ("definition", "use"):
        key = "def" if frame == "definition" else "use"
        others = _others(rng, topic, c, key)
        if not c[key] or not others:
            return None
        return _cap(c[key]) + ".", [_cap(o[key]) + "." for o in others], {}
    if frame in ("property", "cost", "effect", "compare"):
        key = "stm" if frame in ("property", "compare") else frame
        others = _others(rng, topic, c, key)
        if not c[key] or not others:
            return None
        extra = {"o": others[0]["name"]} if frame == "compare" else {}
        return it(_pick(rng, c[key])), [it(_pick(rng, o[key])) for o in others], extra
    if frame == "false":
        others = _others(rng, topic, c, "stm", 1)
        facts = _facts(c)
        true = [facts[int(i)] for i in rng.choice(len(facts), 3, replace=False)]
        return it(_pick(rng, others[0]["stm"])), [it(f) for f in true], {}
    others = _others(rng, topic, c, "name")  # identify
    return _title(c["name"]), [_title(o["name"]) for o in others], {"fact": _pick(rng, _facts(c))}


def make_conceptual(rng, topic: int, concept: int) -> dict:
    c = CONCEPTS[topic][concept]
    for f in rng.permutation(list(FRAMES)):
        parts = _frame_parts(rng, topic, c, str(f))
        if parts:
            break
    correct, wrong, extra = parts
    fields = {"c": c["name"], "C": _cap(c["name"]), "s": _pick(rng, SCENARIOS),
              "noun": TOPICS[topic]["noun"], **extra}
    stem = _cap(_pick(rng, FRAMES[str(f)]).format(**fields))
    pos = int(rng.integers(4))
    options = wrong[:pos] + [correct] + wrong[pos:]
    return {"text": stem, "options": options, "answer_index": pos, "template": None}


def make_template(rng, kind: str) -> dict:
    k = templates.KINDS[kind]
    defaults = {p: _pick(rng, vals) for p, vals in k.params.items()}
    frame, context = int(rng.integers(templates.n_frames(kind))), _pick(rng, SCENARIOS)
    stem, options, answer = templates.render(kind, frame, context, defaults)
    tpl = {"kind": kind, "frame": frame, "context": context, "params": k.params, "defaults": defaults}
    return {"text": stem, "options": options, "answer_index": answer, "template": tpl}


# --- setters, slots and the whole bank ---------------------------------------

def make_setters(rng) -> list[dict]:
    from faker import Faker

    fake = Faker("en_IN")
    fake.seed_instance(int(rng.integers(2**31)))
    setters, names = [], set()
    for s in range(1, config.N_SETTERS + 1):
        name = f"{_pick(rng, ['Prof.', 'Dr.'])} {fake.first_name()} {fake.last_name()}"
        while name in names:
            name = f"{name.split()[0]} {fake.first_name()} {fake.last_name()}"
        names.add(name)
        setters.append({"id": f"S{s:02d}", "name": name, "topics": setter_topics(s),
                        "offset": float(rng.normal(0.0, 0.35))})
    return setters


def make_slots(rng, setters: list[dict]) -> list[dict]:
    """One slot per question: id, topic, setter, difficulty and its concept or template kind."""
    kinds = {t: [] for t in range(config.N_TOPICS)}
    for name, k in templates.KINDS.items():
        kinds[k.topic].append(name)
    queues = {}
    for t in range(config.N_TOPICS):
        tpl = [kinds[t][i % len(kinds[t])] for i in range(12 * TEMPLATES_PER_SETTER_TOPIC)]
        con = [i % len(CONCEPTS[t]) for i in range(12 * (PER_SETTER_TOPIC - TEMPLATES_PER_SETTER_TOPIC))]
        queues[t] = ([tpl[i] for i in rng.permutation(len(tpl))], [con[i] for i in rng.permutation(len(con))])
    slots = []
    for st in setters:
        for t in st["topics"]:
            for n in range(PER_SETTER_TOPIC):
                # + 0.0 turns -0.0 into 0.0: SQLite stores -0.0 as 0, which would change the signed content hash
                b = round(float(np.clip(rng.normal(st["offset"], 0.9), -2.5, 2.5)), 2) + 0.0
                kind_q, con_q = queues[t]
                item = {"kind": kind_q.pop()} if n < TEMPLATES_PER_SETTER_TOPIC else {"concept": con_q.pop()}
                slots.append({"id": f"Q{len(slots) + 1:04d}", "topic": t, "setter_id": st["id"], "b": b, **item})
    return slots


def make_question(rng, slot: dict) -> dict:
    body = (make_template(rng, slot["kind"]) if "kind" in slot
            else make_conceptual(rng, slot["topic"], slot["concept"]))
    return {"id": slot["id"], "topic": slot["topic"], "topic_name": TOPICS[slot["topic"]]["name"],
            "setter_id": slot["setter_id"], "text": body["text"], "options": body["options"],
            "answer_index": body["answer_index"], "difficulty_b": slot["b"],
            "is_template": "kind" in slot, "template": body["template"]}


def build(seed: int = 7) -> tuple[list[dict], list[dict], dict]:
    """(bank, setters, report). Regenerates offending stems until all pairs are distinct enough."""
    started = time.perf_counter()
    rng = np.random.default_rng(seed)
    setters = make_setters(rng)
    slots = make_slots(rng, setters)
    bank = [make_question(rng, s) for s in slots]
    for rounds in range(MAX_ROUNDS + 1):
        offenders, max_cos = find_offenders([q["text"] for q in bank])
        if not offenders:
            break
        for i in sorted(offenders):
            bank[i] = make_question(rng, slots[i])
    else:
        raise RuntimeError(f"bank still has {len(offenders)} too-similar stems after {MAX_ROUNDS} rounds")
    report = {"seed": seed, "questions": len(bank), "templates": sum(q["is_template"] for q in bank),
              "max_cosine": round(max_cos, 4), "rounds": rounds,
              "seconds": round(time.perf_counter() - started, 2)}
    return bank, setters, report


def generate(seed: int = 7) -> list[dict]:
    """Build the bank and write data/bank.json (byte-identical per seed) and data/bank_meta.json."""
    bank, setters, report = build(seed)
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    (config.DATA_DIR / "bank.json").write_bytes(json.dumps(bank, ensure_ascii=False, indent=1).encode("utf-8"))
    meta = {**report, "setters": [{k: s[k] for k in ("id", "name", "topics")} for s in setters]}
    (config.DATA_DIR / "bank_meta.json").write_bytes(json.dumps(meta, ensure_ascii=False, indent=1).encode("utf-8"))
    return bank
