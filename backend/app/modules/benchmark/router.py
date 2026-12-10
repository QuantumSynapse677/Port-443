"""M7 endpoints: start a background benchmark run, poll it, read the results file."""

from fastapi import APIRouter, HTTPException

from app.modules.benchmark import schemas, service

router = APIRouter(prefix="/api", tags=["benchmark"])


@router.post("/benchmark/run", response_model=schemas.RunResponse)
def run(req: schemas.RunRequest) -> dict:
    try:
        return service.start(req.n, req.seed)
    except service.BenchmarkBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/benchmark/status", response_model=schemas.StatusResponse)
def status() -> dict:
    return service.status()


@router.get("/benchmark/results")
def results() -> dict:
    out = service.results()
    if out is None:
        raise HTTPException(status_code=404, detail="No benchmark results yet.")
    return out
