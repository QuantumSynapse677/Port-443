"""Sealing. Each paper is locked under K_c = HKDF(S_c || TK_c || D_c): trustees, time and place.

S_c, the raw shares, TK_c, K_c, the time-key KEK and the ephemeral key exist only inside one call.
"""

import time

from sqlalchemy import delete

from app.core import audit, config, crypto, keystore
from app.core.db import SessionLocal
from app.core.models import Approval, Centre, ReleaseCounter, SealedPaper, utcnow
from app.modules.papers import service as papers
from app.modules.vault import centres, lock, registry, shamir_util, timeclient


class VaultConflict(Exception):
    """A precondition is missing (papers not generated, exam not provisioned)."""


def _seal_one(c: int, exam_id: str, T: str, pk_T: bytes, manifest_priv: bytes) -> tuple[dict, dict]:
    paper = papers.build_paper_json(c)
    pid = paper["paper_id"]
    store = keystore.load("centre", c)
    d_c = store["device"]["d"]
    s_c = crypto.rand_bytes(16)
    wrapped = {j: shamir_util.xor(s, shamir_util.wrap_pad(d_c, exam_id, c, j)) for j, s in shamir_util.split(s_c)}
    tk_c = crypto.rand_bytes(16)
    eph_priv, eph_pub = crypto.new_x25519()
    kt = lock.time_key(crypto.x25519_shared(eph_priv, pk_T), exam_id, c)
    time_nonce, time_ct = crypto.aead_encrypt(kt, tk_c, f"time|{exam_id}|{c}")
    k_c = lock.paper_key(s_c, tk_c, d_c, exam_id, c)
    nonce, ct = crypto.aead_encrypt(k_c, crypto.canonical_json(paper), lock.paper_aad(exam_id, c, pid))
    sig = crypto.sign(manifest_priv, lock.manifest_message(nonce, ct, exam_id, c, pid))
    store["exams"][exam_id] = {"T": T, "paper_id": pid, "paper_nonce": nonce, "paper_ct": ct, "eph_pub": eph_pub,
                               "time_nonce": time_nonce, "time_ct": time_ct, "pk_T": pk_T, "last_counter": 0}
    keystore.save("centre", c, store)
    del s_c, tk_c, k_c, kt, eph_priv, paper  # never written anywhere
    return wrapped, {"centre_id": c, "paper_id": pid, "nonce": nonce, "ciphertext": ct, "manifest_sig": sig}


def _forget_exam(exam_id: str) -> None:
    """Re-provisioning starts clean: no old approvals, share pool or counters."""
    with SessionLocal() as db:
        db.execute(delete(Approval).where(Approval.exam_id == exam_id))
        db.commit()
    for name in (f"pool_{exam_id}", f"counters_{exam_id}"):
        keystore.path("system", name).unlink(missing_ok=True)


def _store_main(rows: list[dict]) -> None:
    with SessionLocal() as db:
        for r in rows:
            db.merge(SealedPaper(**r))
            db.merge(ReleaseCounter(centre_id=r["centre_id"], last_counter=0))
            db.get(Centre, r["centre_id"]).status = "sealed"
        db.commit()


def provision(T_iso: str, exam_id: str = config.EXAM_ID, centre_ids: list[int] | None = None) -> dict:
    if not (config.DATA_DIR / papers.INDEX_FILE).exists():
        raise VaultConflict("Generate papers first.")
    started = time.perf_counter()
    centres.ensure_centres()
    centres.ensure_trustees()
    release, manifest = centres.system_keypair("release"), centres.system_keypair("manifest")
    ids = sorted(int(c) for c in centre_ids) if centre_ids else list(range(1, config.N_CENTRES + 1))
    centres.set_release_pub(release["pub"], ids)
    T = lock.normalise_T(T_iso)
    pk_T = timeclient.fetch_pubkey(exam_id, T)
    _forget_exam(exam_id)
    wrapped_all, rows = {j: {} for j in range(1, config.N_TRUSTEES + 1)}, []
    for c in ids:
        wrapped, row = _seal_one(c, exam_id, T, pk_T, manifest["priv"])
        for j, w in wrapped.items():
            wrapped_all[j][str(c)] = w
        rows.append(row)
    for j, wrapped in wrapped_all.items():
        store = keystore.load("trustee", j)
        store["exams"][exam_id] = {"T": T, "wrapped": wrapped}
        keystore.save("trustee", j, store)
    if exam_id == config.EXAM_ID:
        _store_main(rows)
    registry.save_exam(exam_id, T, crypto.b64e(pk_T), ids, lock.iso_z(utcnow()))
    seconds = round(time.perf_counter() - started, 2)
    audit.log("vault", "provision", "ok", {"exam_id": exam_id, "T": T, "centres": len(ids), "seconds": seconds})
    return {"exam_id": exam_id, "T": T, "sealed": len(ids), "pk_T_b64": crypto.b64e(pk_T), "seconds": seconds}
