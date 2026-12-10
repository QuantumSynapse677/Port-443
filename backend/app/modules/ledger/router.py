"""M4 ledger endpoints."""

from fastapi import APIRouter, HTTPException

from app.modules.ledger import schemas, service

router = APIRouter(prefix="/api", tags=["ledger"])


@router.post("/ledger/commit", response_model=schemas.LedgerOut)
def commit() -> dict:
    try:
        return service.commit()
    except service.LedgerConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=409, detail="Generate papers first.") from exc


@router.get("/ledger", response_model=schemas.LedgerInfo)
def ledger() -> dict:
    try:
        return service.get_ledger()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="No ledger committed yet.") from exc


@router.get("/ledger/proof/{c}", response_model=schemas.Proof)
def proof(c: int) -> dict:
    try:
        return service.proof(c)
    except (KeyError, StopIteration) as exc:
        raise HTTPException(status_code=404, detail="No ledger leaf for this centre.") from exc


@router.post("/ledger/verify", response_model=schemas.VerifyResponse)
def verify(req: schemas.Proof) -> dict:
    return {"valid": service.verify(req.model_dump())}


@router.get("/ledger/verify-all", response_model=schemas.VerifyAllResponse)
def verify_all() -> dict:
    return service.verify_all()
