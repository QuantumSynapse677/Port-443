"""Request and response models for the vault endpoints."""

from typing import Any

from pydantic import BaseModel, Field


class ProvisionRequest(BaseModel):
    exam_time_iso: str | None = Field(None, max_length=40)
    minutes_from_now: float | None = Field(None, gt=0, le=1440)  # DEMO_MODE only


class ProvisionResponse(BaseModel):
    exam_id: str
    T: str
    sealed: int
    pk_T_b64: str
    seconds: float


class StatusResponse(BaseModel):
    exam_id: str
    T: str
    now: str
    seconds_to_T: int
    approvals: int
    threshold: int
    approved_trustees: list[int]
    time_key_available: bool
    sealed: int
    released: int
    opened: int
    online_total: int
    offline_total: int


class TrusteeOut(BaseModel):
    id: int
    name: str
    pub_b64: str
    approved: bool


class ApproveResponse(BaseModel):
    accepted: bool
    approvals: int


class ApproveRaw(BaseModel):
    payload: dict[str, Any]
    signature_b64: str = Field(max_length=200)
    shares: dict[str, str] | None = None


class ChallengeResponse(BaseModel):
    nonce_b64: str
    expires_at: str


class FetchRequest(BaseModel):
    nonce_b64: str = Field(max_length=100)
    signature_b64: str = Field(max_length=200)


class FetchResponse(BaseModel):
    bundle_b64: str
    bytes: int
    counter: int


class OpenRequest(BaseModel):
    bundle_b64: str = Field(max_length=1000)


class OpenResponse(BaseModel):
    paper_id: str
    n_questions: int
    opened_at: str
    paper: dict[str, Any] | None = None


class CentreOut(BaseModel):
    id: int
    name: str
    lat: float
    lon: float
    online: bool
    status: str
