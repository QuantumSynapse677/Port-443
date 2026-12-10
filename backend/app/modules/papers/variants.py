"""Numerical fingerprints: every centre that shares a template question gets its own values.

The defaults are never given to a centre: they belong to the setter's original, so a leak that
uses them points at the setter's memory rather than at a printed paper.
"""

import itertools
import threading
from collections import defaultdict

from app.core import crypto, keystore

_lock = threading.Lock()


def variant_key() -> bytes:
    """32 random bytes in keystore system/variants, created once and reused."""
    with _lock:
        if not keystore.exists("system", "variants"):
            keystore.save("system", "variants", {"key": crypto.rand_bytes(32)})
    return keystore.load("system", "variants")["key"]


def combos(template: dict) -> list[dict]:
    """Every allowed value set of a template question except its defaults."""
    names = list(template["params"])
    every = (dict(zip(names, vals)) for vals in itertools.product(*(template["params"][n] for n in names)))
    return [v for v in every if v != template["defaults"]]


def compute(papers: dict[str, list[str]], assignment: dict[int, str], bank_by_id: dict[str, dict]) -> dict:
    """{qid: {centre: values}} for template questions. Order combos and centres by keyed HMACs and pair them up."""
    key = variant_key()
    centres_of = defaultdict(list)
    for centre, pid in assignment.items():
        for qid in papers[pid]:
            centres_of[qid].append(centre)
    out = {}
    for qid in sorted(centres_of):
        tpl = bank_by_id[qid]["template"]
        if not tpl:
            continue
        options = sorted(combos(tpl), key=lambda v: crypto.hmac256(key, f"{qid}|{crypto.canonical_json(v).decode()}"))
        centres = sorted(centres_of[qid], key=lambda c: crypto.hmac256(key, f"{qid}|{c}"))
        assert len(centres) <= len(options), f"{qid}: {len(centres)} centres but {len(options)} combinations"
        out[qid] = {c: options[i] for i, c in enumerate(centres)}
    return out
