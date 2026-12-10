"""Assignment ledger: every (centre, paper) pair is committed in a signed, salted Merkle tree before the exam.

Why the salts matter: there are only 500 x 500 possible (centre, paper) pairs. Without a random salt in each
leaf, anyone holding the published leaves could hash all 250,000 candidates and read off who got which paper
before the exam. A 16-byte random salt per leaf makes that search hopeless while still letting a centre prove
its own assignment by revealing its salt.

The root is signed with the ledger key and copied into every trustee's keystore, so quietly replacing the root
in the database is detectable: the trustees' independent copies would disagree.
"""

import json

from sqlalchemy import select

from app.core import audit, config, crypto, keystore, merkle
from app.core.db import SessionLocal
from app.core.errors import SecurityViolation, ViolationCode
from app.core.models import Ledger, LedgerLeaf, SealedPaper, utcnow
from app.modules.papers import service as papers
from app.modules.vault import centres


class LedgerConflict(Exception):
    """The exam's assignment is already committed."""


def leaf_bytes(exam_id: str, centre_id: int, paper_id: str, salt: bytes) -> bytes:
    return crypto.canonical_json({"exam_id": exam_id, "centre_id": centre_id, "paper_id": paper_id, "salt": salt})


def _sign_msg(exam_id: str, root: bytes) -> bytes:
    return b"ledger|" + exam_id.encode() + b"|" + root


def _iso(dt) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def commit(exam_id: str = config.EXAM_ID) -> dict:
    with SessionLocal() as db:
        if db.get(Ledger, exam_id) is not None:
            raise LedgerConflict(f"The assignment for {exam_id} is already committed.")
    assignment = papers.forensic_index()["assignment"]
    centres.ensure_centres()  # leaves reference the centres table
    rows = [(c, assignment[c], crypto.rand_bytes(16)) for c in sorted(assignment)]
    leaves = [leaf_bytes(exam_id, c, p, s) for c, p, s in rows]
    tree = merkle.build(leaves)
    key = centres.system_keypair("ledger")
    sig, now = crypto.sign(key["priv"], _sign_msg(exam_id, tree.root)), utcnow()
    with SessionLocal() as db:
        db.add(Ledger(exam_id=exam_id, root=tree.root, signature=sig, committed_at=now))
        db.add_all(LedgerLeaf(exam_id=exam_id, centre_id=c, paper_id=p, salt=s, leaf_hash=merkle.leaf_hash(leaf), leaf_index=i)
                   for i, ((c, p, s), leaf) in enumerate(zip(rows, leaves)))
        db.commit()
    out = {"exam_id": exam_id, "root_hex": tree.root.hex(), "signature_b64": crypto.b64e(sig), "committed_at": _iso(now)}
    (config.DATA_DIR / "ledger_root.json").write_text(json.dumps({**out, "ledger_pub_b64": crypto.b64e(key["pub"])}, indent=1))
    centres.ensure_trustees()
    for j in range(1, config.N_TRUSTEES + 1):
        store = keystore.load("trustee", j)
        store.setdefault("ledger_roots", {})[exam_id] = out["root_hex"]
        keystore.save("trustee", j, store)
    audit.log("ledger", "commit", "ok", {"exam_id": exam_id, "root_hex": out["root_hex"], "leaves": len(rows)})
    return {**out, "leaves": len(rows)}


def ensure_committed(exam_id: str = config.EXAM_ID) -> dict:
    with SessionLocal() as db:
        if db.get(Ledger, exam_id) is None:
            return commit(exam_id)
    return get_ledger(exam_id)


def get_ledger(exam_id: str = config.EXAM_ID) -> dict:
    with SessionLocal() as db:
        row = db.get(Ledger, exam_id)
        n = len(db.scalars(select(LedgerLeaf.id).where(LedgerLeaf.exam_id == exam_id)).all())
    if row is None:
        raise KeyError(exam_id)
    return {"exam_id": exam_id, "root_hex": row.root.hex(), "signature_b64": crypto.b64e(row.signature),
            "committed_at": _iso(row.committed_at), "leaves": n,
            "ledger_pub_b64": crypto.b64e(centres.system_keypair("ledger")["pub"])}


def _rows(exam_id: str) -> list[LedgerLeaf]:
    with SessionLocal() as db:
        return db.scalars(select(LedgerLeaf).where(LedgerLeaf.exam_id == exam_id).order_by(LedgerLeaf.leaf_index)).all()


def _tree(rows: list[LedgerLeaf], exam_id: str) -> merkle.MerkleTree:
    """Rebuilt from the leaf fields; the stored leaf_hash is never trusted."""
    return merkle.build([leaf_bytes(exam_id, r.centre_id, r.paper_id, r.salt) for r in rows])


def proof(centre_id: int, exam_id: str = config.EXAM_ID) -> dict:
    rows = _rows(exam_id)
    row = next(r for r in rows if r.centre_id == centre_id)  # StopIteration -> unknown centre
    led = get_ledger(exam_id)
    path = merkle.proof(_tree(rows, exam_id), row.leaf_index)
    return {"exam_id": exam_id, "centre_id": centre_id, "paper_id": row.paper_id, "salt_b64": crypto.b64e(row.salt),
            "leaf_index": row.leaf_index, "proof": [{"sibling_hex": h.hex(), "sibling_is_left": left} for h, left in path],
            "root_hex": led["root_hex"], "signature_b64": led["signature_b64"]}


def _fail(reason: str, detail: dict | None = None):
    exc = SecurityViolation(ViolationCode.LEDGER_MISMATCH, reason, detail)
    audit.record_violation("ledger", "verify", exc)
    raise exc


def _check_root(exam_id: str, root: bytes) -> None:
    """root must equal the signed database root and every trustee's copy, and the signature must verify."""
    with SessionLocal() as db:
        row = db.get(Ledger, exam_id)
    if row is None:
        _fail("No ledger is committed for this exam.")
    if not crypto.verify(centres.system_keypair("ledger")["pub"], _sign_msg(exam_id, row.root), row.signature):
        _fail("The stored ledger root is not signed by the ledger key.")
    if root != row.root:
        _fail("The recomputed root does not match the signed ledger root.")
    for j in range(1, config.N_TRUSTEES + 1):
        if keystore.load("trustee", j).get("ledger_roots", {}).get(exam_id) != root.hex():
            _fail(f"Trustee {j}'s copy of the ledger root disagrees.", {"trustee": j})


def verify(proof_obj: dict) -> bool:
    exam_id = proof_obj["exam_id"]
    leaf = leaf_bytes(exam_id, int(proof_obj["centre_id"]), proof_obj["paper_id"], crypto.b64d(proof_obj["salt_b64"]))
    path = [(bytes.fromhex(p["sibling_hex"]), bool(p["sibling_is_left"])) for p in proof_obj["proof"]]
    root = bytes.fromhex(proof_obj["root_hex"])
    if not merkle.verify(leaf, path, root):
        _fail("The Merkle proof does not lead to the given root.", {"centre_id": proof_obj["centre_id"]})
    _check_root(exam_id, root)
    return True


def verify_centre(centre_id: int, exam_id: str = config.EXAM_ID) -> bool:
    """Rebuild the whole tree from the leaf fields, check the root, then check the sealed paper matches the leaf."""
    rows = _rows(exam_id)
    _check_root(exam_id, _tree(rows, exam_id).root)
    row = next((r for r in rows if r.centre_id == centre_id), None)
    if row is None:
        _fail("This centre has no ledger leaf.", {"centre_id": centre_id})
    with SessionLocal() as db:
        sealed = db.get(SealedPaper, centre_id) if exam_id == config.EXAM_ID else None
    if sealed is not None and sealed.paper_id != row.paper_id:
        _fail("The sealed paper differs from the committed assignment.", {"centre_id": centre_id})
    return True


def verify_all(exam_id: str = config.EXAM_ID) -> dict:
    """Never raises; records one violation if anything is wrong."""
    rows = _rows(exam_id)
    with SessionLocal() as db:
        sealed = {r.centre_id: r.paper_id for r in db.scalars(select(SealedPaper))} if exam_id == config.EXAM_ID else {}
    bad = [r.centre_id for r in rows
           if merkle.leaf_hash(leaf_bytes(exam_id, r.centre_id, r.paper_id, r.salt)) != r.leaf_hash
           or (r.centre_id in sealed and sealed[r.centre_id] != r.paper_id)]
    try:
        _check_root(exam_id, _tree(rows, exam_id).root if rows else b"")
        root_ok = True
    except SecurityViolation:
        root_ok = False  # already recorded
    if bad and root_ok:
        audit.record_violation("ledger", "verify-all", SecurityViolation(ViolationCode.LEDGER_MISMATCH,
                               "Some ledger leaves do not match their fields or sealed papers.", {"bad": bad}))
    return {"valid": root_ok and not bad, "checked": len(rows), "bad": bad}

