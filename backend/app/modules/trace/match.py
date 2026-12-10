"""Match leaked items to bank questions: character TF-IDF finds candidates; word TF-IDF, fuzzy and embeddings refine."""

from dataclasses import dataclass

import numpy as np

from app.modules.trace import index, settings
from app.modules.trace.normalise import normalise

WEIGHTS = {"char": 0.45, "word": 0.15, "fuzzy": 0.25, "embedding": 0.15}


@dataclass
class Match:
    item_index: int
    qid: str
    score: float
    margin: float
    method: str


def _scores(texts: list[str], cands: np.ndarray, emb_items, char: np.ndarray) -> dict:
    from rapidfuzz import fuzz

    t, b = index.tfidf(), index.bank_data()
    word = (t["word"].transform(texts) @ t["word_m"].T).toarray()
    rows = np.arange(len(texts))[:, None]
    out = {"char": char[rows, cands], "word": word[rows, cands],
           "fuzzy": np.array([[fuzz.token_set_ratio(texts[i], b["norm"][c]) / 100 for c in cands[i]] for i in range(len(texts))])}
    if emb_items is not None:
        out["embedding"] = np.einsum("id,ikd->ik", emb_items, index.bank_embeddings()[cands])
    return out


def match_items(items, embeddings=None) -> list[Match | None]:
    """One sparse product for all items, top 10 candidates each, combined score, threshold."""
    if not items:
        return []
    texts = [normalise(it.stem) for it in items]
    t = index.tfidf()
    char_all = (t["char"].transform(texts) @ t["char_m"].T).toarray()
    cands = np.argsort(-char_all, axis=1)[:, :10]
    emb = embeddings if embeddings is not None else (index.embed([it.stem for it in items]) if index.model() is not None else None)
    comp = _scores(texts, cands, emb, char_all)
    weights = {k: w for k, w in WEIGHTS.items() if k in comp}
    total = sum(weights.values())
    combined = sum(w / total * comp[k] for k, w in weights.items())
    threshold, ids, out = settings.get("ACCEPT_THRESHOLD"), index.bank_data()["ids"], []
    for i, it in enumerate(items):
        order = np.argsort(-combined[i])
        best, second = combined[i, order[0]], combined[i, order[1]]
        if best < threshold:
            out.append(None)
            continue
        names = {"char": "tfidf", "word": "tfidf", "fuzzy": "fuzzy", "embedding": "embedding"}
        method = names[max(weights, key=lambda k: comp[k][i, order[0]])]
        out.append(Match(it.index, ids[cands[i, order[0]]], float(best), float(best - second), method))
    return out
