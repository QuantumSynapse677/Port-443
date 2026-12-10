"""Request and response models for the offline endpoints."""

from typing import Any

from pydantic import BaseModel, Field


class DispatchRequest(BaseModel):
    exam_id: str | None = Field(None, max_length=64)


class DispatchResponse(BaseModel):
    sent: int
    max_bytes: int
    segments_each: int
    centre_ids: list[int]


class InboxItem(BaseModel):
    id: int
    received_at: str
    bytes: int
    payload_b64: str


class FieldOut(BaseModel):
    name: str
    offset: int
    length: int
    hex: str


class DescribeResponse(BaseModel):
    bytes: int
    limit: int
    segments: int
    fields: list[FieldOut]


class OpenSmsRequest(BaseModel):
    message_id: int | None = None
    payload_b64: str | None = Field(None, max_length=1000)


class OpenResponse(BaseModel):
    paper_id: str
    n_questions: int
    opened_at: str
    paper: dict[str, Any] | None = None
