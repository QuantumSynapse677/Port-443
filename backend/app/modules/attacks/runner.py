"""Runs ONE attack inside a sandbox (GHOST_DATA_DIR / GHOST_KEYSTORE_DIR point at a copy) and prints one JSON line:
{attack_id, blocked, code, reason, check, sandbox_audit_seq, duration_ms, steps}.

Usage: python -m app.modules.attacks.runner <attack_id>   (started by attacks.service, never against live data)
Each attack calls the real code; a SecurityViolation means a named check stopped it.
"""

import json
import secrets
import sys
import time
from datetime import timedelta

from app.core import audit, config, crypto, keystore
from app.core.errors import SecurityViolation, ViolationCode

STEPS: list[str] = []


def step(text: str) -> None:
    STEPS.append(text)


def sandbox_exam(centre_ids: list[int], seconds_until_T: float) -> tuple[str, str]:
    """A throwaway exam ATK-<6 hex> for just these centres; returns (exam_id, T)."""
    from app.core.models import utcnow
    from app.modules.vault import lock, service as vault

    exam_id = f"ATK-{secrets.token_hex(3)}"
    T = vault.provision(lock.iso_z(utcnow() + timedelta(seconds=seconds_until_T)), exam_id=exam_id, centre_ids=centre_ids)["T"]
    step(f"provisioned throwaway exam {exam_id} for centres {centre_ids}, T = {T}")
    return exam_id, T


def wait_until_T(T: str) -> None:
    from app.core.models import utcnow
    from app.modules.vault import lock

    delay = (lock.parse_z(T) - utcnow()).total_seconds() + 0.3
    if delay > 0:
        time.sleep(delay)
    step("waited until after T")


def approve(j: int, exam_id: str) -> dict:
    from app.modules.vault import release_service
    from app.modules.vault.trustee_device import TrusteeDevice

    a = TrusteeDevice(j).approve(exam_id)
    release_service.submit_approval(a["payload"], a["signature"], a["shares"])
    return a


def released_exam(centre_ids: list[int]) -> str:
    exam_id, T = sandbox_exam(centre_ids, 2)
    for j in (1, 2, 3):
        approve(j, exam_id)
    step("trustees 1, 2 and 3 approved")
    wait_until_T(T)
    return exam_id


# --- the attacks ---------------------------------------------------------------------------

def full_collusion_before_T():
    from app.modules.vault import release_service

    exam_id, _ = sandbox_exam([12], 3600)
    for j in range(1, 6):
        approve(j, exam_id)
    step("all 5 trustees approved")
    keystore.load("centre", 12)["device"]["d"]
    step("attacker read centre 12's device secret D_c")
    step("asked the release service for centre 12's bundle before T")
    release_service.build_bundle(12, exam_id)


def two_trustees_only():
    from app.modules.vault import release_service

    exam_id, T = sandbox_exam([12], 2)
    approve(1, exam_id)
    approve(2, exam_id)
    step("trustees 1 and 2 approved")
    wait_until_T(T)
    release_service.build_bundle(12, exam_id)


def forged_approval():
    from app.modules.vault import release_service
    from app.modules.vault.trustee_device import TrusteeDevice

    exam_id, _ = sandbox_exam([12], 3600)
    a = TrusteeDevice(3).approve(exam_id)
    forged = crypto.sign(crypto.new_ed25519()[0], crypto.canonical_json(a["payload"]))
    step("built an approval in trustee 3's name and signed it with the attacker's own key")
    release_service.submit_approval(a["payload"], forged, a["shares"])


def replayed_approval():
    from app.modules.vault import release_service

    exam_id, _ = sandbox_exam([12], 3600)
    a = approve(1, exam_id)
    step("captured trustee 1's genuine approval and submitted it again")
    release_service.submit_approval(a["payload"], a["signature"], a["shares"])


def stale_approval():
    from app.core.models import utcnow
    from app.modules.vault import lock, release_service
    from app.modules.vault.trustee_device import TrusteeDevice

    exam_id, _ = sandbox_exam([12], 3600)
    a = TrusteeDevice(2).approve(exam_id)
    payload = {**a["payload"], "issued_at": lock.iso_z(utcnow() - timedelta(hours=2))}
    sig = crypto.sign(keystore.load("trustee", 2)["priv"], crypto.canonical_json(payload))
    step("signed an approval dated two hours ago with trustee 2's real key")
    release_service.submit_approval(payload, sig, a["shares"])


def _offline_centre() -> int:
    from sqlalchemy import select

    from app.core.db import SessionLocal
    from app.core.models import Centre

    with SessionLocal() as db:
        return db.scalars(select(Centre.id).where(Centre.online.is_(False)).order_by(Centre.id)).first()


def sms_replay():
    from app.modules.offline import service as offline, sms_gateway

    c = _offline_centre()
    exam_id = released_exam([c])
    offline.dispatch_sms(exam_id, [c])
    msg = sms_gateway.inbox(c)[0]["id"]
    offline.open_from_sms(c, msg, exam_id=exam_id)
    step(f"offline centre {c} opened its paper from SMS {msg}")
    copy = sms_gateway.replay(msg)
    step(f"the attacker replayed the same SMS as message {copy}")
    offline.open_from_sms(c, copy, exam_id=exam_id)


def sms_tamper():
    from app.modules.offline import service as offline, sms_gateway

    c = _offline_centre()
    exam_id = released_exam([c])
    offline.dispatch_sms(exam_id, [c])
    msg = sms_gateway.inbox(c)[0]["id"]
    sms_gateway.tamper(msg, 70)
    step(f"the untrusted carrier flipped byte 70 of SMS {msg}")
    offline.open_from_sms(c, msg, exam_id=exam_id)


def wrong_centre():
    from app.modules.vault import release_service
    from app.modules.vault.centre_device import CentreDevice

    exam_id = released_exam([12, 13])
    bundle = release_service.build_bundle(12, exam_id)
    step("fed centre 12's valid bundle to centre 13's device")
    CentreDevice(13, exam_id).open_bundle(bundle)


def ledger_tamper():
    from app.core.db import SessionLocal
    from app.core.models import LedgerLeaf
    from app.modules.ledger import service as ledger

    with SessionLocal() as db:
        leaf = db.query(LedgerLeaf).filter_by(exam_id=config.EXAM_ID, centre_id=12).one()
        leaf.paper_id = "P0001" if leaf.paper_id != "P0001" else "P0002"
        db.commit()
    step("changed centre 12's paper in the ledger table")
    ledger.verify_centre(12)


def unsigned_question():
    from app.modules.bank import service as bank

    q = {"setter_id": "S01", "topic": 0, "text": "Which data structure is best for an undo feature in an editor?",
         "options": ["Stack", "Queue", "Heap", "Trie"], "answer_index": 0, "difficulty_b": 0.0}
    step("submitted a question to the bank without any eSign signature")
    bank.submit_question(q, "", "", "")


def tampered_question():
    from app.core.db import SessionLocal
    from app.core.models import Question
    from app.modules.bank import esign_mock

    with SessionLocal() as db:
        row = db.get(Question, "Q0001")
        row.text = row.text.replace(" ", " not ", 1)
        db.commit()
        step("inserted one word into signed question Q0001 in the database")
        esign_mock.verify_question_signature(row)


def ciphertext_swap():
    from app.core.db import SessionLocal
    from app.core.models import SealedPaper
    from app.modules.vault import service as vault

    with SessionLocal() as db:
        a, b = db.get(SealedPaper, 12), db.get(SealedPaper, 13)
        a.ciphertext, b.ciphertext = b.ciphertext, a.ciphertext
        db.commit()
    step("swapped the sealed ciphertexts of centres 12 and 13")
    vault.verify_manifest(12)


def fake_qr():
    import base64

    from app.core.db import SessionLocal
    from app.core.models import Copy, utcnow
    from app.modules.printing import qr, scan

    with SessionLocal() as db:
        if db.get(Copy, "012-004") is None:
            db.add(Copy(copy_id="012-004", centre_id=12, seat_no=4, created_at=utcnow()))
            db.commit()
    code = qr.make_qr_payload(12, 4, 1, "page 1 of copy 012-004")
    step(f"genuine page code for centre 12, seat 4 scans as {scan.verify_qr(code, 4)['status']}")
    raw = bytearray(base64.urlsafe_b64decode(code + "=" * (-len(code) % 4)))
    raw[7:9] = (5).to_bytes(2, "big")
    forged = base64.urlsafe_b64encode(bytes(raw)).rstrip(b"=").decode()
    result = scan.verify_qr(forged, 5)
    step(f"the code edited to claim seat 5 scans as {result['status']}")
    if result["status"] != "GENUINE":
        raise SecurityViolation(ViolationCode.BAD_SIGNATURE, result["reason"])


def legit_release():
    from app.modules.vault import release_service
    from app.modules.vault.centre_device import CentreDevice

    exam_id = released_exam([12])
    nonce, _ = release_service.issue_challenge(12, exam_id)
    release_service.check_challenge(12, nonce, CentreDevice(12, exam_id).answer_challenge(nonce), exam_id)
    step("centre 12 answered the challenge with its device key")
    paper = CentreDevice(12, exam_id).open_bundle(release_service.build_bundle(12, exam_id))
    step(f"fetched the 158-byte bundle and opened paper {paper['paper_id']} with {len(paper['questions'])} questions")


CHECKS = {
    "full_collusion_before_T": "vault.timeclient.fetch_secret (the time server refuses sk_T before T)",
    "two_trustees_only": "vault.release_service.build_bundle (3 of 5 approvals needed)",
    "forged_approval": "vault.release_service.submit_approval (trustee signature)",
    "replayed_approval": "vault.release_service.submit_approval (nonce never reused)",
    "stale_approval": "vault.release_service.submit_approval (approval age)",
    "sms_replay": "vault.centre_device.CentreDevice.open_bundle (counter must increase)",
    "sms_tamper": "vault.centre_device.CentreDevice.open_bundle (release-service signature)",
    "wrong_centre": "vault.centre_device.CentreDevice.open_bundle (exam and centre in the bundle)",
    "ledger_tamper": "ledger.service.verify_centre (signed Merkle root and trustee copies)",
    "unsigned_question": "bank.esign_mock.verify_question_signature (eSign required)",
    "tampered_question": "bank.esign_mock.verify_question_signature (content hash)",
    "ciphertext_swap": "vault.service.verify_manifest (system manifest signature)",
    "fake_qr": "printing.scan.verify_qr (centre device signature on the page code)",
    "legit_release": "full release path",
}


def run(attack_id: str) -> dict:
    fn = globals()[attack_id]
    started = time.perf_counter()
    out = {"attack_id": attack_id, "blocked": False, "code": None, "reason": "", "check": CHECKS[attack_id],
           "sandbox_audit_seq": None}
    try:
        fn()
        out["reason"] = "The action went through." if attack_id != "legit_release" else "Released and opened normally."
    except SecurityViolation as exc:
        seq = exc.audit_seq if exc.audit_seq is not None else (audit.recent(1)[0]["seq"] if audit.recent(1) else None)
        out.update(blocked=True, code=exc.code.value, reason=exc.reason, sandbox_audit_seq=seq)
    out.update(duration_ms=round((time.perf_counter() - started) * 1000, 1), steps=STEPS)
    return out


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1])))
