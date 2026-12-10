"""Request and response models for the ledger endpoints."""

from pydantic import BaseModel


class LedgerOut(BaseModel):
    exam_id: str
    root_hex: str
    signature_b64: str
    committed_at: str
    leaves: int


class LedgerInfo(LedgerOut):
    ledger_pub_b64: str


class ProofStep(BaseModel):
    sibling_hex: str
    sibling_is_left: bool


class Proof(BaseModel):
    exam_id: str
    centre_id: int
    paper_id: str
    salt_b64: str
    leaf_index: int
    proof: list[ProofStep]
    root_hex: str
    signature_b64: str


class VerifyResponse(BaseModel):
    valid: bool


class VerifyAllResponse(BaseModel):
    valid: bool
    checked: int
    bad: list[int]
