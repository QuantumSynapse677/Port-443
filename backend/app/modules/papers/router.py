"""M2 endpoints: generate, report, fairness curves, reproduce."""

from fastapi import APIRouter, HTTPException

from app.modules.papers import schemas, service

router = APIRouter(prefix="/api", tags=["papers"])


@router.post("/papers/generate", response_model=schemas.Report)
def generate(req: schemas.GenerateRequest) -> dict:
    try:
        return service.generate_all(bytes.fromhex(req.seed_hex) if req.seed_hex else None, req.force)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except service.RegenerationRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/papers/report", response_model=schemas.Report)
def report() -> dict:
    rep = service.get_report()
    if rep is None:
        raise HTTPException(status_code=404, detail="Papers have not been generated yet.")
    return rep


@router.get("/papers/fairness", response_model=schemas.FairnessResponse)
def fairness() -> dict:
    try:
        return service.fairness_report()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Papers have not been generated yet.") from exc


@router.post("/papers/reproduce", response_model=schemas.ReproduceResponse)
def reproduce(req: schemas.ReproduceRequest) -> dict:
    try:
        return service.reproduce(req.seed_hex)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Papers have not been generated yet.") from exc
