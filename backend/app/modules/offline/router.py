"""M4 offline endpoints."""

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from app.core import config
from app.modules.offline import payload, schemas, service, sms_gateway
from app.modules.vault.provision import VaultConflict
from app.modules.vault.timeclient import TimeServerUnavailable

router = APIRouter(prefix="/api", tags=["offline"])


def _guard(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except TimeServerUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except VaultConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"Not found: {exc}") from exc


@router.post("/offline/dispatch", response_model=schemas.DispatchResponse)
def dispatch(req: schemas.DispatchRequest) -> dict:
    return _guard(service.dispatch_sms, req.exam_id or config.EXAM_ID)


@router.get("/offline/inbox/{c}", response_model=list[schemas.InboxItem])
def inbox(c: int) -> list[dict]:
    return sms_gateway.inbox(c)


@router.get("/offline/describe/{message_id}", response_model=schemas.DescribeResponse)
def describe(message_id: int) -> dict:
    return payload.describe(_guard(sms_gateway.get, message_id)["payload"])


@router.get("/offline/qr/{message_id}.png")
def qr(message_id: int) -> Response:
    return Response(content=_guard(service.qr_png, message_id), media_type="image/png")


@router.post("/offline/{c}/open-sms", response_model=schemas.OpenResponse)
def open_sms(c: int, req: schemas.OpenSmsRequest) -> dict:
    if req.message_id is None and not req.payload_b64:
        raise HTTPException(status_code=422, detail="Give message_id or payload_b64.")
    try:
        return _guard(service.open_from_sms, c, req.message_id, req.payload_b64)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="payload_b64 is not base64") from exc
