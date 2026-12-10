"""M3 endpoints. A missing time server is HTTP 503 with the start command; missing preconditions are 409."""

from datetime import timedelta

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from app.core import config, crypto, keystore
from app.core.models import utcnow
from app.modules.offline import payload
from app.modules.vault import lock, release_service, schemas, service
from app.modules.vault.centre_device import CentreDevice
from app.modules.vault.provision import VaultConflict
from app.modules.vault.timeclient import TimeServerUnavailable
from app.modules.vault.trustee_device import TrusteeDevice

router = APIRouter(prefix="/api", tags=["vault"])


def _guard(fn, *args):
    try:
        return fn(*args)
    except TimeServerUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except VaultConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (KeyError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=f"Not found: {exc}") from exc


@router.post("/vault/provision", response_model=schemas.ProvisionResponse)
def provision(req: schemas.ProvisionRequest) -> dict:
    if req.minutes_from_now is not None:
        if not config.DEMO_MODE:
            raise HTTPException(status_code=403, detail="minutes_from_now is allowed only in DEMO_MODE.")
        when = lock.iso_z(utcnow() + timedelta(minutes=req.minutes_from_now))
    elif req.exam_time_iso:
        when = req.exam_time_iso
    else:
        raise HTTPException(status_code=422, detail="Give exam_time_iso or minutes_from_now.")
    return _guard(service.provision, when)


@router.get("/release/status", response_model=schemas.StatusResponse)
def status() -> dict:
    return _guard(service.release_status)


@router.get("/trustees", response_model=list[schemas.TrusteeOut])
def trustees() -> list[dict]:
    return service.list_trustees()


@router.post("/trustees/{j}/approve", response_model=schemas.ApproveResponse)
def approve(j: int) -> dict:
    if not keystore.exists("trustee", j):
        return release_service.submit_approval({"trustee_id": j}, b"", None)  # audited UNKNOWN_TRUSTEE
    a = _guard(TrusteeDevice(j).approve, config.EXAM_ID)
    return release_service.submit_approval(a["payload"], a["signature"], a["shares"])


@router.post("/trustees/approve-raw", response_model=schemas.ApproveResponse)
def approve_raw(req: schemas.ApproveRaw) -> dict:
    try:
        signature = crypto.b64d(req.signature_b64)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="signature_b64 is not base64") from exc
    return release_service.submit_approval(req.payload, signature, req.shares)


@router.get("/centres/{c}/challenge", response_model=schemas.ChallengeResponse)
def challenge(c: int) -> dict:
    nonce, expires = release_service.issue_challenge(c)
    return {"nonce_b64": crypto.b64e(nonce), "expires_at": expires}


def _fetch(c: int, nonce: bytes, signature: bytes) -> dict:
    release_service.check_challenge(c, nonce, signature)
    bundle = _guard(release_service.build_bundle, c)
    return {"bundle_b64": crypto.b64e(bundle), "bytes": len(bundle), "counter": payload.decode(bundle)["counter"]}


@router.post("/centres/{c}/fetch", response_model=schemas.FetchResponse)
def fetch(c: int, req: schemas.FetchRequest) -> dict:
    try:
        nonce, signature = crypto.b64d(req.nonce_b64), crypto.b64d(req.signature_b64)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="nonce_b64 and signature_b64 must be base64") from exc
    return _fetch(c, nonce, signature)


def _open(c: int, bundle: bytes) -> dict:
    paper = _guard(CentreDevice(c).open_bundle, bundle)
    ex = keystore.load("centre", c)["exams"][config.EXAM_ID]
    return {"paper_id": paper["paper_id"], "n_questions": len(paper["questions"]), "opened_at": ex["opened_at"],
            "paper": paper if config.DEMO_MODE else None}


@router.post("/centres/{c}/open", response_model=schemas.OpenResponse)
def open_paper(c: int, req: schemas.OpenRequest) -> dict:
    try:
        bundle = crypto.b64d(req.bundle_b64)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="bundle_b64 is not base64") from exc
    return _open(c, bundle)


@router.post("/centres/{c}/release-and-open", response_model=schemas.OpenResponse)
def release_and_open(c: int) -> dict:
    """DEMO_MODE: the simulated centre device answers the challenge, fetches its bundle and opens it."""
    if not config.DEMO_MODE:
        raise HTTPException(status_code=404)
    nonce, _ = release_service.issue_challenge(c)
    fetched = _fetch(c, nonce, _guard(CentreDevice(c).answer_challenge, nonce))
    return _open(c, crypto.b64d(fetched["bundle_b64"]))


@router.get("/dashboard/centres", response_model=list[schemas.CentreOut])
def dashboard() -> list[dict]:
    return service.dashboard_centres()


@router.get("/vault/manifest/{c}")
def manifest(c: int) -> JSONResponse:
    _guard(service.verify_manifest, c)
    return JSONResponse({"manifest_ok": True})
