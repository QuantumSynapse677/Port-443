"""Shared response shapes (CLAUDE.md section 9). Module-specific schemas live in each module."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class BlockedResponse(BaseModel):
    blocked: Literal[True] = True
    code: str
    reason: str
    detail: dict[str, Any] = Field(default_factory=dict)


class HealthResponse(BaseModel):
    ok: bool
    modules: list[str] = Field(default_factory=list)


class AuditEntry(BaseModel):
    seq: int
    ts: str
    actor: str
    action: str
    outcome: Literal["ok", "blocked"]
    detail: dict[str, Any]
    hash: str


class AuditVerifyResponse(BaseModel):
    valid: bool
    entries: int
    first_bad_seq: int | None = None


# --- TraceResult (M6) --------------------------------------------------------

Verdict = Literal["SINGLE_SOURCE", "MIXED_SOURCE", "SETTER_MEMORY", "FABRICATED", "INCONCLUSIVE"]


class TraceMatch(BaseModel):
    leak_index: int
    question_id: str
    score: float
    method: Literal["tfidf", "fuzzy", "embedding"]
    numbers: list[float] = Field(default_factory=list)
    numeric_centres: list[int] = Field(default_factory=list)


class TraceHypothesis(BaseModel):
    papers: list[str]
    centres: list[int]
    log_score: float
    confidence: float = Field(ge=0.0, le=1.0)
    explained: int


class SetterSuspect(BaseModel):
    setter_id: str
    share: float = Field(ge=0.0, le=1.0)


class SeatHint(BaseModel):
    centre_id: int
    seat_no: int
    kendall_tau: float


class TraceResult(BaseModel):
    verdict: Verdict
    confidence: float = Field(ge=0.0, le=1.0)
    n_items: int
    n_matched: int
    n_unmatched: int
    decoy_estimate: float
    matches: list[TraceMatch] = Field(default_factory=list)
    hypotheses: list[TraceHypothesis] = Field(default_factory=list)
    setter_suspects: list[SetterSuspect] = Field(default_factory=list)
    seat_hint: SeatHint | None = None
    evidence: list[str] = Field(default_factory=list)
    uncertainty_note: str


# --- AttackResult (M8) -------------------------------------------------------

class AttackResult(BaseModel):
    attack_id: str
    title: str
    blocked: bool
    code: str | None = None
    reason: str = ""
    check: str = ""
    audit_seq: int | None = None
    duration_ms: float = 0.0
    steps: list[str] = Field(default_factory=list)  # M8: what the attack tried
