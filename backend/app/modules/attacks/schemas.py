"""Response models for the attack console (AttackResult lives in core.schemas)."""

from pydantic import BaseModel

from app.core.schemas import AttackResult


class AttackOut(BaseModel):
    id: str
    title: str
    description: str
    category: str
    expected_code: str | None


class Preconditions(BaseModel):
    ready: bool
    missing: list[str]


class RunAllResponse(BaseModel):
    results: list[AttackResult]
    blocked: int
    total: int
    control_ok: bool
    seconds: float
