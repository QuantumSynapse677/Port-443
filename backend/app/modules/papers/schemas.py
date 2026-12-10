"""Request and response models for the papers endpoints."""

from pydantic import BaseModel, Field


class GenerateRequest(BaseModel):
    seed_hex: str | None = Field(None, pattern=r"^[0-9a-fA-F]{64}$")  # DEMO_MODE only
    force: bool = False  # DEMO_MODE only


class ReproduceRequest(BaseModel):
    seed_hex: str = Field(pattern=r"^[0-9a-fA-F]{64}$")


class ReproduceResponse(BaseModel):
    seed_commitment_ok: bool
    matches: bool


class ThetaStat(BaseModel):
    min: float
    max: float
    spread: float
    target: float


class Exposure(BaseModel):
    min: int
    max: int
    mean: float


class Report(BaseModel):
    papers: int
    seed_commitment: str
    fairness: dict[str, ThetaStat]
    max_overlap: int
    mean_overlap: float
    max_setter_in_paper: int
    max_pair: int
    max_triple: int
    exposure: Exposure
    excluded_questions: int
    restarts: int
    seconds: float
    generated_at: str


class CurvePoint(BaseModel):
    theta: float
    expected: float


class Curve(BaseModel):
    paper_id: str
    points: list[CurvePoint]


class FairnessResponse(BaseModel):
    thetas: list[float]
    target: dict[str, float]
    spread: dict[str, float]
    band: float
    curves: list[Curve]
