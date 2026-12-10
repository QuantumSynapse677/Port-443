"""Cached search structures over the bank and the forensic index. Call reload() after re-seeding or regenerating."""

import hashlib
import json
import logging

import numpy as np

from app.core import config
from app.modules.bank import service as bank
from app.modules.papers import service as papers
from app.modules.trace import settings
from app.modules.trace.normalise import normalise

log = logging.getLogger("ghostpaper.trace")
_cache: dict = {}
MODEL_NAME = "all-MiniLM-L6-v2"


def reload() -> None:
    _cache.clear()


def bank_data() -> dict:
    if "bank" not in _cache:
        qs = bank.load_bank()
        _cache["bank"] = {"questions": qs, "ids": [q["id"] for q in qs], "pos": {q["id"]: i for i, q in enumerate(qs)},
                          "norm": [normalise(q["text"]) for q in qs], "by_id": {q["id"]: q for q in qs}}
    return _cache["bank"]


def tfidf() -> dict:
    if "tfidf" not in _cache:
        from sklearn.feature_extraction.text import TfidfVectorizer

        norm = bank_data()["norm"]
        char = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
        word = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
        _cache["tfidf"] = {"char": char, "char_m": char.fit_transform(norm), "word": word, "word_m": word.fit_transform(norm)}
    return _cache["tfidf"]


def model():
    """The sentence-transformer, or None when embeddings are off or cannot load."""
    mode = settings.embeddings_mode()
    if mode == "off":
        return None
    if "model" not in _cache:
        try:
            from sentence_transformers import SentenceTransformer

            _cache["model"] = SentenceTransformer(MODEL_NAME, device="cpu")
        except Exception as exc:  # noqa: BLE001 - any load failure means embeddings off
            if mode == "on":
                raise
            log.warning("Embeddings off: %s", exc)
            _cache["model"] = None
    return _cache["model"]


def bank_embeddings():
    m = model()
    if m is None:
        return None
    if "emb" not in _cache:
        b = bank_data()
        digest = hashlib.sha256(json.dumps([b["ids"], b["norm"]]).encode()).hexdigest()
        npy, meta = config.DATA_DIR / "bank_embeddings.npy", config.DATA_DIR / "bank_embeddings.json"
        if npy.exists() and meta.exists() and json.loads(meta.read_text())["sha256"] == digest:
            _cache["emb"] = np.load(npy)
        else:
            _cache["emb"] = m.encode(b["norm"], batch_size=64, normalize_embeddings=True, show_progress_bar=False)
            np.save(npy, _cache["emb"])
            meta.write_text(json.dumps({"sha256": digest, "model": MODEL_NAME}))
    return _cache["emb"]


def embed(texts: list[str]):
    m = model()
    return None if m is None else m.encode([normalise(t) for t in texts], normalize_embeddings=True, show_progress_bar=False)


def forensic() -> dict:
    if "forensic" not in _cache:
        idx = papers.forensic_index()
        q_papers: dict[str, set] = {}
        for pid, qids in idx["papers"].items():
            for q in qids:
                q_papers.setdefault(q, set()).add(pid)
        _cache["forensic"] = {"papers": idx["papers"], "assignment": idx["assignment"],
                              "paper_centre": {p: c for c, p in idx["assignment"].items()},
                              "q_papers": q_papers, "variants": idx["variants"],
                              "paper_sets": {p: set(qs) for p, qs in idx["papers"].items()}}
    return _cache["forensic"]
