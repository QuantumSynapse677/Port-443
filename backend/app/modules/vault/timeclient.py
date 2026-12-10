"""Talks to the time server, pins its signing key on first contact and verifies every response."""

from datetime import datetime, timezone

from app.core import audit, config, crypto, keystore
from app.core.errors import SecurityViolation, ViolationCode

START_HINT = "Time server unreachable: start it with uvicorn timeserver.main:app --port 8001 from backend/."
_clients: dict = {}


class TimeServerUnavailable(Exception):
    pass


def _client():
    url = config.TIMESERVER_URL
    if url not in _clients:
        if url == "inprocess":
            from fastapi.testclient import TestClient

            from timeserver.main import app

            _clients[url] = TestClient(app)
        else:
            import httpx

            _clients[url] = httpx.Client(base_url=url, timeout=5)
    return _clients[url]


def _fail(code: ViolationCode, reason: str, detail: dict | None = None):
    exc = SecurityViolation(code, reason, detail)
    audit.record_violation("timeclient", "time server", exc)
    raise exc


def _get(path: str, **params):
    import httpx

    try:
        return _client().get(path, params=params)
    except (httpx.TransportError, OSError) as exc:
        raise TimeServerUnavailable(START_HINT) from exc


def _pin() -> bytes:
    if not keystore.exists("system", "timeserver_pin"):
        pub = crypto.b64d(_get("/time/identity").json()["pub_b64"])
        keystore.save("system", "timeserver_pin", {"pub": pub})
    return keystore.load("system", "timeserver_pin")["pub"]


def _verified(res) -> dict:
    data = res.json()
    fields = {k: v for k, v in data.items() if k != "sig_b64"}
    if not crypto.verify(_pin(), crypto.canonical_json(fields), crypto.b64d(data.get("sig_b64", ""))):
        _fail(ViolationCode.BAD_SIGNATURE, "Time server response does not match the pinned key.")
    return fields


def fetch_pubkey(exam_id: str, T: str) -> bytes:
    data = _verified(_get("/time/pubkey", exam_id=exam_id, T=T))
    if data["type"] != "pubkey" or data["exam_id"] != exam_id or data["T"] != T:
        _fail(ViolationCode.BAD_SIGNATURE, "Time server answered for a different exam or time.")
    return crypto.b64d(data["pk_b64"])


def fetch_secret(exam_id: str, T: str) -> bytes:
    res = _get("/time/key", exam_id=exam_id, T=T)
    if res.status_code == 403 and res.json().get("code") == "TOO_EARLY":
        _fail(ViolationCode.TOO_EARLY, res.json()["reason"], res.json().get("detail"))
    data = _verified(res)
    sk = crypto.b64d(data["sk_b64"])
    if data["type"] != "key" or crypto.x25519_pub(sk) != fetch_pubkey(exam_id, T):
        _fail(ViolationCode.BAD_CREDENTIAL, "Time key does not match the published public key.")
    return sk


def server_now_info() -> tuple[datetime, bool]:
    """(time server clock as naive UTC, fell_back_to_local)."""
    try:
        now = _verified(_get("/time/now"))["now"]
        return datetime.fromisoformat(now.replace("Z", "+00:00")).replace(tzinfo=None), False
    except TimeServerUnavailable:
        return datetime.now(timezone.utc).replace(tzinfo=None), True


def server_now() -> datetime:
    return server_now_info()[0]
