"""Time server: identity, T normalisation, signed pubkey, TOO_EARLY before T, key after T, pinning."""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

import timeserver.main as ts
from app.core import crypto, keystore
from app.core.errors import SecurityViolation
from app.modules.vault import timeclient

client = TestClient(ts.app)
FUTURE = "2099-01-01T00:00:00Z"


def _signed_ok(data: dict) -> bool:
    pub = crypto.b64d(client.get("/time/identity").json()["pub_b64"])
    fields = {k: v for k, v in data.items() if k != "sig_b64"}
    return crypto.verify(pub, crypto.canonical_json(fields), crypto.b64d(data["sig_b64"]))


def test_identity():
    assert len(crypto.b64d(client.get("/time/identity").json()["pub_b64"])) == 32


def test_normalise_T():
    assert ts.normalise_T("2026-12-10T15:30:00+05:30") == "2026-12-10T10:00:00Z"
    assert ts.normalise_T("2026-12-10T10:00:00Z") == "2026-12-10T10:00:00Z"
    assert ts.normalise_T("2026-12-10T10:00:00") == "2026-12-10T10:00:00Z"


def test_pubkey_at_any_time():
    data = client.get("/time/pubkey", params={"exam_id": "TS-1", "T": FUTURE}).json()
    assert data["type"] == "pubkey" and data["T"] == FUTURE and _signed_ok(data)


def test_key_before_T():
    res = client.get("/time/key", params={"exam_id": "TS-1", "T": FUTURE})
    body = res.json()
    assert res.status_code == 403 and body["blocked"] is True and body["code"] == "TOO_EARLY"
    assert body["reason"] == "Time server will not release the key before T" and body["detail"]["T"] == FUTURE


def test_key_after_T(monkeypatch):
    monkeypatch.setattr(ts, "now_utc", lambda: datetime(2099, 1, 1, 0, 0, 1, tzinfo=timezone.utc))
    data = client.get("/time/key", params={"exam_id": "TS-1", "T": FUTURE}).json()
    pk = client.get("/time/pubkey", params={"exam_id": "TS-1", "T": FUTURE}).json()["pk_b64"]
    assert data["type"] == "key" and _signed_ok(data)
    assert crypto.x25519_pub(crypto.b64d(data["sk_b64"])) == crypto.b64d(pk)


def test_pin_mismatch():
    timeclient.fetch_pubkey("TS-1", FUTURE)  # creates the real pin
    real = keystore.load("system", "timeserver_pin")
    keystore.save("system", "timeserver_pin", {"pub": crypto.new_ed25519()[1]})
    try:
        with pytest.raises(SecurityViolation) as exc:
            timeclient.fetch_pubkey("TS-1", FUTURE)
        assert exc.value.code.value == "BAD_SIGNATURE"
    finally:
        keystore.save("system", "timeserver_pin", real)
