"""Request and response models for the trace endpoints (TraceResult lives in core.schemas)."""

from typing import Literal

from pydantic import BaseModel, Field

from app.core.schemas import TraceResult


class TextRequest(BaseModel):
    text: str = Field(min_length=1, max_length=200_000)


class ImageResponse(BaseModel):
    ocr_text: str
    result: TraceResult


class SampleRequest(BaseModel):
    kind: Literal["single", "mixed2", "mixed3", "setter", "fabricated"]
    seed: int | None = None


class SampleResponse(BaseModel):
    text: str
    truth: dict
