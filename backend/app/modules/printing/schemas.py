"""Request and response models for the print station and scanner endpoints."""

from pydantic import BaseModel, Field


class VerifyResponse(BaseModel):
    centre_id: int
    paper_id: str
    manifest_ok: bool
    ledger_ok: bool
    esign_ok: bool
    questions_checked: int


class CopiesRequest(BaseModel):
    seats: int = Field(30, ge=1, le=500)


class CopiesResponse(BaseModel):
    copy_ids: list[str]


class CopyOut(BaseModel):
    copy_id: str
    seat_no: int


class ReceiptRequest(BaseModel):
    printer_id: str = Field(max_length=64)
    copy_ids: list[str] = Field(min_length=1, max_length=500)


class ReceiptResponse(BaseModel):
    receipt_id: int
    signature_b64: str
    printed_at: str
    printer_pub_b64: str


class ScanRequest(BaseModel):
    qr: str = Field(max_length=400)
    scanned_at_seat: int | None = None


class ScanResponse(BaseModel):
    status: str
    copy_id: str | None
    centre_id: int | None
    seat_no: int | None
    page: int | None
    reason: str
