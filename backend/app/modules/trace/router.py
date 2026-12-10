"""M6 endpoints. The tracer reads the forensic index, so every call needs the investigator token."""

import hmac
import os
import threading

import numpy as np
from fastapi import APIRouter, Depends, File, Header, HTTPException, UploadFile

from app.core import audit, config
from app.core.errors import SecurityViolation, ViolationCode
from app.core.schemas import TraceResult
from app.modules.trace import schemas, service, settings, synth

router = APIRouter(prefix="/api", tags=["trace"])


def _warm_up() -> None:
    """Build the tracer's index and embeddings in the background so the first trace in a demo is fast."""
    from app.modules.trace import index

    try:
        index.tfidf()
        index.bank_embeddings()
        index.forensic()
    except Exception as exc:  # noqa: BLE001 - warm-up is best effort (e.g. before papers exist)
        print(f"trace warm-up skipped: {exc}")


if os.getenv("GHOST_TRACE_WARMUP") == "1":
    threading.Thread(target=_warm_up, daemon=True).start()


def investigator(x_investigator_token: str | None = Header(None)) -> None:
    if not x_investigator_token or not hmac.compare_digest(x_investigator_token, settings.investigator_token()):
        exc = SecurityViolation(ViolationCode.BAD_CREDENTIAL, "The leak tracer needs a valid X-Investigator-Token header.")
        audit.record_violation("leak-tracer", "auth", exc)
        raise exc


@router.post("/trace/text", response_model=TraceResult, dependencies=[Depends(investigator)])
def trace_text(req: schemas.TextRequest) -> dict:
    return service.trace_text(req.text)


@router.post("/trace/image", response_model=schemas.ImageResponse, dependencies=[Depends(investigator)])
def trace_image(file: UploadFile = File(...)) -> dict:
    data = file.file.read()
    try:
        return service.trace_image(data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/trace/sample", response_model=schemas.SampleResponse, dependencies=[Depends(investigator)])
def sample(req: schemas.SampleRequest) -> dict:
    if not config.DEMO_MODE:
        raise HTTPException(status_code=404)
    text, truth = synth.make_leak(req.kind, np.random.default_rng(req.seed), edit=0.05, decoy=0.10)
    return {"text": text, "truth": truth}
