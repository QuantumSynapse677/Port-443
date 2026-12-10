"""M0 contract tests: every other module depends on these behaviours."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core import audit, crypto, keystore, merkle
from app.core.db import SessionLocal
from app.core.errors import SecurityViolation, ViolationCode
from app.main import _security_violation_handler, app


# --- crypto ------------------------------------------------------------------

def test_sign_verify_passes_and_fails_on_tamper():
    priv, pub = crypto.new_ed25519()
    sig = crypto.sign(priv, b"release VTX14")
    assert len(priv) == 32 and len(pub) == 32 and len(sig) == 64
    assert crypto.verify(pub, b"release VTX14", sig)
    assert not crypto.verify(pub, b"release VTX15", sig)
    assert not crypto.verify(crypto.new_ed25519()[1], b"release VTX14", sig)
    assert not crypto.verify(pub, b"release VTX14", b"\x00" * 64)
    assert not crypto.verify(b"short", b"x", sig)  # malformed key: False, not an exception
    assert crypto.ed25519_pub(priv) == pub


def test_aead_round_trip_and_failures():
    key = crypto.rand_bytes(32)
    nonce, ct = crypto.aead_encrypt(key, b"paper", aad="VTX14|1|P0001")
    assert len(nonce) == 12
    assert crypto.aead_decrypt(key, nonce, ct, aad="VTX14|1|P0001") == b"paper"
    for bad_key, bad_aad, bad_ct in [
        (key, "VTX14|2|P0001", ct),                        # wrong context
        (crypto.rand_bytes(32), "VTX14|1|P0001", ct),      # wrong key
        (key, "VTX14|1|P0001", ct[:-1] + bytes([ct[-1] ^ 1])),  # tampered
    ]:
        with pytest.raises(SecurityViolation) as err:
            crypto.aead_decrypt(bad_key, nonce, bad_ct, aad=bad_aad)
        assert err.value.code is ViolationCode.DECRYPT_FAILED


def test_x25519_shared_secret_matches_both_sides():
    a_priv, a_pub = crypto.new_x25519()
    b_priv, b_pub = crypto.new_x25519()
    assert crypto.x25519_pub(a_priv) == a_pub
    assert crypto.x25519_shared(a_priv, b_pub) == crypto.x25519_shared(b_priv, a_pub)


def test_hkdf_and_hmac_are_deterministic_and_separated():
    ikm = b"\x01" * 32
    assert crypto.hkdf(ikm, "paper|VTX14|1") == crypto.hkdf(ikm, "paper|VTX14|1")
    assert crypto.hkdf(ikm, "paper|VTX14|1") != crypto.hkdf(ikm, "paper|VTX14|2")
    assert len(crypto.hkdf(ikm, "wrap", length=16)) == 16
    assert crypto.hmac256(b"k", "m") == crypto.hmac256(b"k", b"m")
    assert crypto.sha256("abc").hex().startswith("ba7816bf")


def test_canonical_json_is_stable():
    a = {"b": 1, "a": [3, {"y": 2, "x": 1}], "c": "छात्र"}
    b = {"c": "छात्र", "a": [3, {"x": 1, "y": 2}], "b": 1}
    assert crypto.canonical_json(a) == crypto.canonical_json(b)
    assert crypto.canonical_json({"k": b"\x00\x01"}) == b'{"k":"AAE="}'
    assert b" " not in crypto.canonical_json({"a": 1, "b": 2})


def test_b64_round_trip():
    data = crypto.rand_bytes(40)
    assert crypto.b64d(crypto.b64e(data)) == data


# --- merkle ------------------------------------------------------------------

@pytest.mark.parametrize("n", [1, 2, 3, 7, 500])
def test_merkle_proofs_verify_and_detect_changes(n):
    leaves = [f"centre-{i}|P{i:04d}".encode() for i in range(n)]
    tree = merkle.build(leaves)
    for i in range(n):
        path = merkle.proof(tree, i)
        assert merkle.verify(leaves[i], path, tree.root)
        assert not merkle.verify(leaves[i] + b"x", path, tree.root)
    changed = list(leaves)
    changed[n // 2] = b"tampered"
    assert merkle.build(changed).root != tree.root


def test_merkle_rejects_empty_and_bad_index():
    with pytest.raises(ValueError):
        merkle.build([])
    with pytest.raises(IndexError):
        merkle.proof(merkle.build([b"a"]), 1)


def test_merkle_leaf_cannot_pose_as_node():
    tree = merkle.build([b"a", b"b"])
    fake_leaf = merkle.leaf_hash(b"a") + merkle.leaf_hash(b"b")
    assert merkle.build([fake_leaf]).root != tree.root


# --- keystore ----------------------------------------------------------------

def test_keystore_round_trip_with_bytes():
    data = {"d_c": crypto.rand_bytes(16), "nested": {"pk": crypto.rand_bytes(32)}, "counter": 3, "ids": [1, 2]}
    original = keystore.load("centre", 12) if keystore.exists("centre", 12) else None  # shared test keystore
    try:
        keystore.save("centre", 12, data)
        assert keystore.exists("centre", 12)
        assert keystore.load("centre", 12) == data
        assert keystore.path("centre", 12).name == "12.json"
    finally:
        if original is None:
            keystore.path("centre", 12).unlink(missing_ok=True)
        else:
            keystore.save("centre", 12, original)


def test_keystore_rejects_unsafe_ids_and_roles():
    for bad_id in ["../system/esp", "a/b", "", "x" * 65]:
        with pytest.raises(ValueError):
            keystore.path("centre", bad_id)
    with pytest.raises(ValueError):
        keystore.path("attacker", 1)
    with pytest.raises(FileNotFoundError):
        keystore.load("trustee", "missing")


# --- audit -------------------------------------------------------------------

def test_audit_chain_valid_then_detects_edit(clean_audit):
    for i in range(3):
        audit.log("tester", f"step-{i}", "ok", {"i": i})
    assert audit.verify_chain()
    assert audit.chain_status()["entries"] == 3
    with SessionLocal() as db:
        db.execute(text("UPDATE audit_log SET detail_json = :d WHERE seq = 2"), {"d": '{"i":99}'})
        db.commit()
    status = audit.chain_status()
    assert status["valid"] is False and status["first_bad_seq"] == 2


def test_audit_detects_deleted_row(clean_audit):
    for i in range(3):
        audit.log("tester", f"step-{i}", "ok")
    with SessionLocal() as db:
        db.execute(text("DELETE FROM audit_log WHERE seq = 2"))
        db.commit()
    assert not audit.verify_chain()


def test_audit_rejects_bad_outcome():
    with pytest.raises(ValueError):
        audit.log("tester", "x", "maybe")


# --- errors and API ----------------------------------------------------------

def test_unknown_violation_code_is_rejected():
    with pytest.raises(ValueError):
        SecurityViolation("NOT_A_CODE", "x")


def test_blocked_handler_returns_exact_shape_and_audits(clean_audit):
    test_app = FastAPI()
    test_app.add_exception_handler(SecurityViolation, _security_violation_handler)

    @test_app.get("/api/dummy")
    def dummy():
        raise SecurityViolation(ViolationCode.TOO_EARLY, "Exam time not reached.", {"T": "2026-12-12T09:00:00Z"})

    res = TestClient(test_app).get("/api/dummy")
    assert res.status_code == 403
    assert res.json() == {
        "blocked": True, "code": "TOO_EARLY",
        "reason": "Exam time not reached.", "detail": {"T": "2026-12-12T09:00:00Z"},
    }
    entries = audit.recent(1)
    assert entries[0]["outcome"] == "blocked" and entries[0]["detail"]["code"] == "TOO_EARLY"


def test_violation_is_audited_only_once(clean_audit):
    exc = SecurityViolation("REPLAY", "Old counter.")
    first = audit.record_violation("vault", "open_bundle", exc)
    assert audit.record_violation("api", "POST /x", exc) == first
    assert audit.chain_status()["entries"] == 1


def test_core_endpoints(clean_audit):
    client = TestClient(app)
    health = client.get("/api/health")
    assert health.status_code == 200 and health.json()["ok"] is True
    audit.log("tester", "hello", "ok")
    assert client.get("/api/audit?limit=5").json()[0]["action"] == "hello"
    assert client.get("/api/audit/verify").json() == {"valid": True, "entries": 1, "first_bad_seq": None}
