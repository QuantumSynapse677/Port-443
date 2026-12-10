"""Bank service: seeding (every question eSigned through the real OTP flow), queries, submission, rendering."""

import importlib
import json
import secrets
import threading
import time
from collections import defaultdict
from statistics import mean, pstdev

from sqlalchemy import delete, func, select

from app.core import audit, config, crypto
from app.core.db import SessionLocal, init_db
from app.core.models import EsignCert, Question, Setter
from app.modules.bank import esign_mock, generator, templates
from app.modules.bank.topics import TOPICS

_cache: dict = {"list": None, "by_id": None}
_submit_lock = threading.Lock()
META_FILE = "bank_meta.json"


def _clear_cache() -> None:
    _cache["list"] = _cache["by_id"] = None


def _meta() -> dict:
    path = config.DATA_DIR / META_FILE
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _summary() -> dict:
    with SessionLocal() as db:
        questions = db.scalar(select(func.count()).select_from(Question))
        setters = db.scalar(select(func.count()).select_from(Setter))
        tpl = db.scalar(select(func.count()).select_from(Question).where(Question.is_template.is_(True)))
    meta = _meta()
    return {"questions": questions, "setters": setters, "templates": tpl,
            "max_cosine": meta.get("max_cosine"), "seconds": meta.get("seed_seconds", 0.0)}


def _sign_all(bank: list[dict]) -> dict[str, tuple[dict, str]]:
    """One OTP transaction per setter, one batch signature call for all of that setter's questions."""
    by_setter = defaultdict(list)
    for q in bank:
        by_setter[q["setter_id"]].append(q)
    signed = {}
    for setter_id, qs in by_setter.items():
        txn_id, otp, _ = esign_mock._open_txn(setter_id)  # the simulated setter device receives the OTP
        res = esign_mock.sign_batch_with_otp(txn_id, otp, [esign_mock.content_hash(q) for q in qs])
        for q, sig in zip(qs, res["signatures"]):
            signed[q["id"]] = (sig, res["cert"]["cert_id"])
    return signed


def _row(q: dict, sig: dict, cert_id: str) -> Question:
    return Question(id=q["id"], topic=q["topic"], setter_id=q["setter_id"], text=q["text"],
                    options_json=json.dumps(q["options"], ensure_ascii=False), answer_index=q["answer_index"],
                    difficulty_b=q["difficulty_b"], is_template=q["is_template"],
                    template_json=json.dumps(q["template"], ensure_ascii=False) if q["template"] else None,
                    content_hash=bytes.fromhex(sig["doc_hash"]), signature=crypto.b64d(sig["signature_b64"]),
                    cert_id=cert_id, signed_at=esign_mock.parse_iso(sig["signed_at"]), status="accepted")


def _clear_tables() -> None:
    """Delete questions, certificates and setters, in foreign-key order."""
    with SessionLocal() as db:
        for model in (Question, EsignCert, Setter):
            db.execute(delete(model))
        db.commit()
    _clear_cache()


def seed_bank(seed: int = 7, reset: bool = False) -> dict:
    """Generate, insert and eSign the whole bank. Idempotent unless reset=True (DEMO_MODE only)."""
    init_db()
    if _summary()["questions"]:
        if not reset:
            return _summary()
        if not config.DEMO_MODE:
            raise PermissionError("Bank reset is allowed only in DEMO_MODE.")
    _clear_tables()  # also removes leftovers of an interrupted seed
    started = time.perf_counter()
    bank = generator.generate(seed)
    meta = _meta()
    with SessionLocal() as db:
        db.add_all(Setter(id=s["id"], name=s["name"], vid_token=secrets.token_hex(16)) for s in meta["setters"])
        db.commit()
    signed = _sign_all(bank)
    with SessionLocal() as db:
        db.add_all(_row(q, *signed[q["id"]]) for q in bank)
        db.commit()
    seconds = round(time.perf_counter() - started, 2)
    meta["seed_seconds"] = seconds
    (config.DATA_DIR / META_FILE).write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    audit.log("bank", "seed", "ok", {"questions": len(bank), "setters": len(meta["setters"]), "seconds": seconds})
    _clear_cache()
    return _summary()


def ensure_seeded(seed: int = 7) -> dict:
    """Seed the bank once; later calls just return the summary. Other modules' tests call this."""
    return seed_bank(seed)


# --- reading -----------------------------------------------------------------

def _to_dict(r: Question) -> dict:
    return {"id": r.id, "topic": r.topic, "topic_name": TOPICS[r.topic]["name"], "setter_id": r.setter_id,
            "text": r.text, "options": json.loads(r.options_json), "answer_index": r.answer_index,
            "difficulty_b": r.difficulty_b, "is_template": r.is_template,
            "template": json.loads(r.template_json) if r.template_json else None, "status": r.status,
            "content_hash": r.content_hash.hex() if r.content_hash else None,
            "signature_b64": crypto.b64e(r.signature) if r.signature else None, "cert_id": r.cert_id,
            "signed_at": esign_mock.iso(r.signed_at) if r.signed_at else None}


def load_bank() -> list[dict]:
    """All accepted questions in the bank.json shape plus status and signature fields (cached)."""
    if _cache["list"] is None:
        with SessionLocal() as db:
            rows = db.scalars(select(Question).where(Question.status == "accepted").order_by(Question.id)).all()
        _cache["list"] = [_to_dict(r) for r in rows]
        _cache["by_id"] = {q["id"]: q for q in _cache["list"]}
    return _cache["list"]


def reload_bank() -> list[dict]:
    """load_bank() after dropping the cache, so changes made directly in the database are seen."""
    _clear_cache()
    return load_bank()


def get_question(qid: str) -> dict:
    load_bank()
    return _cache["by_id"][qid]  # KeyError for an unknown id


def render_with_values(q: dict, values: dict) -> dict:
    """The question as a centre sees it: template questions re-rendered with that centre's values (no answer)."""
    tpl = q.get("template")
    if not tpl or not values:
        return {"qid": q["id"], "topic": q["topic"], "text": q["text"], "options": list(q["options"])}
    bad = [k for k, v in values.items() if v not in tpl["params"].get(k, [])]
    if bad:
        raise ValueError(f"values not allowed for {q['id']}: {bad}")
    stem, options, _ = templates.render(tpl["kind"], tpl["frame"], tpl["context"], {**tpl["defaults"], **values})
    return {"qid": q["id"], "topic": q["topic"], "text": stem, "options": options}


def render_question(qid: str, centre_id: int) -> dict:
    """Render with the values M2 assigned to this centre, or the defaults while M2 is not built."""
    try:
        papers = importlib.import_module("app.modules.papers.service")
    except ModuleNotFoundError as exc:
        if exc.name != "app.modules.papers.service":
            raise
        values = {}
    else:
        values = papers.variant_values(centre_id, qid)
    return render_with_values(get_question(qid), values)


def stats() -> dict:
    bank = load_bank()
    with SessionLocal() as db:
        n_setters = db.scalar(select(func.count()).select_from(Setter))
    topics, setters = defaultdict(set), defaultdict(set)
    for q in bank:
        topics[q["topic"]].add(q["setter_id"])
        setters[q["setter_id"]].add(q["topic"])
    b = [q["difficulty_b"] for q in bank]
    return {"questions": len(bank), "setters": n_setters, "templates": sum(q["is_template"] for q in bank),
            "signed": sum(q["signature_b64"] is not None for q in bank), "max_cosine": _meta().get("max_cosine"),
            "per_topic": [{"topic": t, "name": TOPICS[t]["name"], "count": sum(q["topic"] == t for q in bank),
                           "setters": len(topics[t])} for t in sorted(topics)],
            "per_setter": [{"setter_id": s, "count": sum(q["setter_id"] == s for q in bank), "topics": sorted(setters[s])}
                           for s in sorted(setters)],
            "difficulty": {"mean": round(mean(b), 3) if b else 0.0, "sd": round(pstdev(b), 3) if b else 0.0}}


def list_setters() -> list[dict]:
    topics, counts = defaultdict(set), defaultdict(int)
    for q in load_bank():
        topics[q["setter_id"]].add(q["topic"])
        counts[q["setter_id"]] += 1
    with SessionLocal() as db:
        rows = db.scalars(select(Setter).order_by(Setter.id)).all()
    return [{"id": s.id, "name": s.name, "topics": sorted(topics[s.id]), "vid_hint": s.vid_token[-4:],
             "questions": counts[s.id]} for s in rows]


def list_questions(topic: int | None, setter: str | None, limit: int, offset: int) -> dict:
    """Metadata only: the bank is confidential, so no options or answers, and a preview only in DEMO_MODE."""
    query = select(Question)
    if topic is not None:
        query = query.where(Question.topic == topic)
    if setter:
        query = query.where(Question.setter_id == setter)
    with SessionLocal() as db:
        total = db.scalar(select(func.count()).select_from(query.subquery()))
        rows = db.scalars(query.order_by(Question.id).limit(limit).offset(offset)).all()
    items = [{"id": r.id, "topic": r.topic, "setter_id": r.setter_id, "difficulty_b": r.difficulty_b,
              "is_template": r.is_template, "status": r.status, "signed": r.signature is not None,
              "preview": r.text[:60] if config.DEMO_MODE else None} for r in rows]
    return {"items": items, "total": total}


# --- submission and verification ---------------------------------------------

def _check_shape(question: dict) -> None:
    opts = question.get("options") or []
    if len(opts) != 4 or len(set(opts)) != 4:
        raise ValueError("A question needs exactly 4 distinct options.")
    if not 0 <= question["answer_index"] <= 3 or not 0 <= question["topic"] < config.N_TOPICS:
        raise ValueError("answer_index must be 0-3 and topic 0-9.")
    if not -2.5 <= question["difficulty_b"] <= 2.5:
        raise ValueError("difficulty_b must be between -2.5 and 2.5.")
    with SessionLocal() as db:
        if db.get(Setter, question["setter_id"]) is None:
            raise ValueError("Unknown setter.")


def submit_question(question: dict, signature_b64: str, cert_id: str, signed_at: str) -> dict:
    """Accept a new question only after its eSign verifies; ids continue from Q3001."""
    _check_shape(question)
    q = {**question, "template": None}
    signed = {**q, "content_hash": esign_mock.content_hash(q), "signature_b64": signature_b64,
              "cert_id": cert_id, "signed_at": signed_at}
    esign_mock.verify_question_signature(signed)
    with _submit_lock, SessionLocal() as db:
        last = db.scalar(select(func.max(Question.id))) or "Q0000"
        qid = f"Q{int(last[1:]) + 1:04d}"
        sig = {"doc_hash": signed["content_hash"], "signature_b64": signature_b64, "signed_at": signed_at}
        db.add(_row({**q, "id": qid, "is_template": False}, sig, cert_id))
        db.commit()
    audit.log("bank", "submit", "ok", {"question_id": qid, "setter_id": question["setter_id"]})
    _clear_cache()
    return {"question_id": qid, "status": "accepted"}


def verify_question(qid: str) -> dict:
    with SessionLocal() as db:
        row = db.get(Question, qid)
    if row is None:
        raise KeyError(qid)
    esign_mock.verify_question_signature(row)
    return {"valid": True, "setter_id": row.setter_id, "cert_id": row.cert_id, "signed_at": esign_mock.iso(row.signed_at)}
