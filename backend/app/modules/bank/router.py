"""M1 endpoints. Thin: parse, call the service or the eSign mock, return JSON.
Security failures are SecurityViolation (403 via the M0 handler); shape errors are 422."""

from fastapi import APIRouter, HTTPException, Query

from app.modules.bank import esign_mock, schemas, service

router = APIRouter(prefix="/api", tags=["bank"])


@router.post("/bank/seed", response_model=schemas.SeedResponse)
def seed(req: schemas.SeedRequest) -> dict:
    try:
        return service.seed_bank(req.seed, req.reset)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/bank/stats", response_model=schemas.StatsResponse)
def stats() -> dict:
    return service.stats()


@router.get("/bank/setters", response_model=list[schemas.SetterOut])
def setters() -> list[dict]:
    return service.list_setters()


@router.get("/bank/questions", response_model=schemas.QuestionList)
def questions(topic: int | None = Query(None, ge=0, le=9), setter: str | None = Query(None, max_length=8),
              limit: int = Query(20, ge=1, le=200), offset: int = Query(0, ge=0)) -> dict:
    return service.list_questions(topic, setter, limit, offset)


@router.post("/esign/hash", response_model=schemas.HashResponse)
def esign_hash(req: schemas.HashRequest) -> dict:
    return {"doc_hash": esign_mock.content_hash({**req.question.model_dump(), "template": None})}


@router.post("/esign/otp", response_model=schemas.OtpResponse)
def esign_otp(req: schemas.OtpRequest) -> dict:
    return esign_mock.request_otp(req.setter_id)


@router.post("/esign/sign", response_model=schemas.SignResponse)
def esign_sign(req: schemas.SignRequest) -> dict:
    return esign_mock.sign_with_otp(req.txn_id, req.otp, req.doc_hash)


@router.get("/esign/certs/{cert_id}", response_model=schemas.Cert)
def esign_cert(cert_id: str) -> dict:
    cert = esign_mock.get_cert(cert_id)
    if cert is None:
        raise HTTPException(status_code=404, detail="Unknown certificate.")
    return cert


@router.post("/questions/submit", response_model=schemas.SubmitResponse)
def submit(req: schemas.SubmitRequest) -> dict:
    try:
        return service.submit_question(req.question.model_dump(), req.signature_b64, req.cert_id, req.signed_at)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/questions/{qid}/verify", response_model=schemas.VerifyResponse)
def verify(qid: str) -> dict:
    try:
        return service.verify_question(qid)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown question.") from exc
