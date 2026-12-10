"""M8 endpoints: list attacks, check preconditions, run one or all (each in a sandbox)."""

from fastapi import APIRouter, HTTPException

from app.core.schemas import AttackResult
from app.modules.attacks import schemas, service

router = APIRouter(prefix="/api", tags=["attacks"])


def _ready() -> None:
    pre = service.preconditions()
    if not pre["ready"]:
        raise HTTPException(status_code=409, detail=f"Run scripts/demo_setup first; missing: {', '.join(pre['missing'])}")


@router.get("/attacks", response_model=list[schemas.AttackOut])
def attacks() -> list[dict]:
    return service.list_attacks()


@router.get("/attacks/preconditions", response_model=schemas.Preconditions)
def preconditions() -> dict:
    return service.preconditions()


@router.post("/attacks/run-all", response_model=schemas.RunAllResponse)
def run_all() -> dict:
    _ready()
    return service.run_all()


@router.post("/attacks/{attack_id}/run", response_model=AttackResult)
def run(attack_id: str) -> dict:
    _ready()
    try:
        return service.run_attack(attack_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown attack.") from exc
