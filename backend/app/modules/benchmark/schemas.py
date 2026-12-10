"""Request and response models for the benchmark endpoints."""

from pydantic import BaseModel, Field


class RunRequest(BaseModel):
    n: int = Field(1000, ge=1, le=5000)
    seed: int = 7


class RunResponse(BaseModel):
    job_id: str
    status: str


class StatusResponse(BaseModel):
    status: str
    done: int
    total: int
    started_at: str | None
    error: str | None = None
