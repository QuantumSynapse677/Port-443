"""Time server: a separate trust domain (port 8001). It releases the X25519 private key for (exam, T) only at or after T.

It imports only config, crypto, keystore and errors: no shared database and no shared audit log.
sk_T = hkdf(master, f'timekey|{exam_id}|{T}'), so nothing per exam is stored and a restart changes nothing.
"""

from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core import config, crypto, keystore
from app.core.errors import SecurityViolation, ViolationCode

_schedule: dict[str, str] = {}


def now_utc() -> datetime:
    """The server clock (tests monkeypatch this)."""
    return datetime.now(timezone.utc)


def _parse(text: str) -> datetime:
    dt = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


def normalise_T(text: str) -> str:
    """Any ISO 8601 time (Z or an offset) -> UTC 'YYYY-MM-DDTHH:MM:SSZ'."""
    return _parse(text).strftime("%Y-%m-%dT%H:%M:%SZ")


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _keys() -> dict:
    if not keystore.exists("timeserver", "main"):
        priv, pub = crypto.new_ed25519()
        keystore.save("timeserver", "main", {"sign_priv": priv, "sign_pub": pub, "master": crypto.rand_bytes(32)})
    return keystore.load("timeserver", "main")


def secret_for(exam_id: str, T: str) -> bytes:
    return crypto.hkdf(_keys()["master"], f"timekey|{exam_id}|{T}", 32)


def _signed(fields: dict) -> dict:
    return {**fields, "sig_b64": crypto.b64e(crypto.sign(_keys()["sign_priv"], crypto.canonical_json(fields)))}


app = FastAPI(title="Ghost Paper time server", version="0.1.0")


@app.exception_handler(SecurityViolation)
async def _blocked(_request, exc: SecurityViolation) -> JSONResponse:
    return JSONResponse(status_code=403, content=exc.to_response())


@app.get("/time/identity")
def identity() -> dict:
    return {"pub_b64": crypto.b64e(_keys()["sign_pub"])}


@app.get("/time/now")
def now() -> dict:
    return _signed({"type": "now", "now": _iso(now_utc())})


@app.get("/time/pubkey")
def pubkey(exam_id: str = Query(..., max_length=64), T: str = Query(..., max_length=40)) -> dict:
    T = normalise_T(T)
    return _signed({"type": "pubkey", "exam_id": exam_id, "T": T,
                    "pk_b64": crypto.b64e(crypto.x25519_pub(secret_for(exam_id, T)))})


@app.get("/time/key")
def key(exam_id: str = Query(..., max_length=64), T: str = Query(..., max_length=40)) -> dict:
    T, now_dt = normalise_T(T), now_utc()
    if now_dt < _parse(T):
        raise SecurityViolation(ViolationCode.TOO_EARLY, "Time server will not release the key before T",
                                {"T": T, "now": _iso(now_dt)})
    return _signed({"type": "key", "exam_id": exam_id, "T": T, "sk_b64": crypto.b64e(secret_for(exam_id, T))})


class ScheduleIn(BaseModel):
    exam_id: str
    T: str


@app.post("/time/admin/schedule")
def schedule(req: ScheduleIn) -> dict:
    """Remembered for display only; it changes no keys."""
    if not config.DEMO_MODE:
        raise HTTPException(status_code=404)
    _schedule[req.exam_id] = normalise_T(req.T)
    return {"exam_id": req.exam_id, "T": _schedule[req.exam_id]}


@app.get("/time/schedule")
def get_schedule() -> list[dict]:
    now_dt = now_utc()
    return [{"exam_id": e, "T": T, "seconds_to_T": round((_parse(T) - now_dt).total_seconds())} for e, T in _schedule.items()]
