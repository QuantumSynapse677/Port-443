"""A simulated centre device. It holds D_c, its device key, the sealed paper and its last-seen counter."""

import json

from app.core import audit, config, crypto, keystore
from app.core.db import SessionLocal
from app.core.errors import SecurityViolation, ViolationCode
from app.core.models import Centre, utcnow
from app.modules.offline import payload
from app.modules.vault import lock, shamir_util


class CentreDevice:
    def __init__(self, c: int, exam_id: str = config.EXAM_ID):
        self.c, self.exam_id = int(c), exam_id

    @staticmethod
    def create(c: int, release_pub: bytes | None = None) -> bytes:
        priv, pub = crypto.new_ed25519()
        keystore.save("centre", int(c), {"device": {"d": crypto.rand_bytes(16), "dev_priv": priv, "dev_pub": pub,
                                                    "release_pub": release_pub}, "exams": {}})
        return pub

    def _store(self) -> dict:
        return keystore.load("centre", self.c)

    def answer_challenge(self, nonce: bytes) -> bytes:
        return crypto.sign(self._store()["device"]["dev_priv"], lock.challenge_message(self.exam_id, self.c, nonce))

    def open_bundle(self, bundle: bytes) -> dict:
        try:
            return self._open(bundle)
        except SecurityViolation as exc:
            audit.record_violation(f"centre-{self.c}", "open_bundle", exc)
            raise

    def _open(self, bundle: bytes) -> dict:
        f = payload.decode(bundle)
        store = self._store()
        dev, ex, exam, c = store["device"], store["exams"].get(self.exam_id), self.exam_id, self.c
        if not dev["release_pub"] or not crypto.verify(dev["release_pub"], f["body"], f["signature"]):
            raise SecurityViolation(ViolationCode.BAD_SIGNATURE, "Bundle is not signed by the release service.")
        if ex is None or f["exam_no"] != payload.exam_no(exam) or f["centre_id"] != c:
            raise SecurityViolation(ViolationCode.WRONG_TARGET, "Bundle is for another exam or centre.",
                                    {"bundle_centre": f["centre_id"], "centre": c})
        if f["counter"] <= ex["last_counter"]:
            raise SecurityViolation(ViolationCode.REPLAY, "Bundle counter is not newer than the last one seen.",
                                    {"counter": f["counter"], "last_counter": ex["last_counter"]})
        if crypto.x25519_pub(f["sk_t"]) != ex["pk_T"]:
            raise SecurityViolation(ViolationCode.BAD_CREDENTIAL, "Time key does not match the exam's public time key.")
        tk = crypto.aead_decrypt(lock.time_key(crypto.x25519_shared(f["sk_t"], ex["eph_pub"]), exam, c),
                                 ex["time_nonce"], ex["time_ct"], f"time|{exam}|{c}")
        k = self._paper_key(f["shares"], tk, dev["d"])
        paper = json.loads(crypto.aead_decrypt(k, ex["paper_nonce"], ex["paper_ct"], lock.paper_aad(exam, c, ex["paper_id"])))
        ex.update(last_counter=f["counter"], k_c=k, opened_at=lock.iso_z(utcnow()))
        keystore.save("centre", c, store)
        if exam == config.EXAM_ID:
            with SessionLocal() as db:
                db.get(Centre, c).status = "opened"
                db.commit()
        audit.log("vault", "open", "ok", {"centre": c, "exam_id": exam, "counter": f["counter"]})
        return paper

    def _paper_key(self, shares: list, tk: bytes, d_c: bytes) -> bytes:
        try:
            s_c = shamir_util.combine([(j, shamir_util.xor(w, shamir_util.wrap_pad(d_c, self.exam_id, self.c, j))) for j, w in shares])
        except ValueError as exc:
            raise SecurityViolation(ViolationCode.DECRYPT_FAILED, "Trustee shares do not combine.") from exc
        return lock.paper_key(s_c, tk, d_c, self.exam_id, self.c)

    def read_paper(self) -> dict:
        ex = self._store()["exams"].get(self.exam_id) or {}
        if "k_c" not in ex:
            exc = SecurityViolation(ViolationCode.TOO_EARLY, "This centre has not opened its paper yet.")
            audit.record_violation(f"centre-{self.c}", "read_paper", exc)
            raise exc
        return json.loads(crypto.aead_decrypt(ex["k_c"], ex["paper_nonce"], ex["paper_ct"],
                                              lock.paper_aad(self.exam_id, self.c, ex["paper_id"])))
