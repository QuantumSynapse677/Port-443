"""Request and response models for the bank and eSign endpoints. Datetimes are ISO 8601 strings ending in Z."""

from pydantic import BaseModel, Field, field_validator


class SeedRequest(BaseModel):
    seed: int = 7
    reset: bool = False


class SeedResponse(BaseModel):
    questions: int
    setters: int
    templates: int
    max_cosine: float | None
    seconds: float


class TopicStat(BaseModel):
    topic: int
    name: str
    count: int
    setters: int


class SetterStat(BaseModel):
    setter_id: str
    count: int
    topics: list[int]


class Difficulty(BaseModel):
    mean: float
    sd: float


class StatsResponse(BaseModel):
    questions: int
    setters: int
    templates: int
    signed: int
    max_cosine: float | None
    per_topic: list[TopicStat]
    per_setter: list[SetterStat]
    difficulty: Difficulty


class SetterOut(BaseModel):
    id: str
    name: str
    topics: list[int]
    vid_hint: str
    questions: int


class QuestionItem(BaseModel):
    id: str
    topic: int
    setter_id: str
    difficulty_b: float
    is_template: bool
    status: str
    signed: bool
    preview: str | None


class QuestionList(BaseModel):
    items: list[QuestionItem]
    total: int


class QuestionIn(BaseModel):
    setter_id: str = Field(pattern=r"^S\d{2}$")
    topic: int = Field(ge=0, le=9)
    text: str = Field(min_length=10, max_length=2000)
    options: list[str] = Field(min_length=4, max_length=4)
    answer_index: int = Field(ge=0, le=3)
    difficulty_b: float = Field(ge=-2.5, le=2.5)

    @field_validator("options")
    @classmethod
    def distinct_options(cls, v: list[str]) -> list[str]:
        if len(set(v)) != 4 or any(not o.strip() for o in v):
            raise ValueError("options must be 4 distinct, non-empty strings")
        return v


class HashRequest(BaseModel):
    question: QuestionIn


class HashResponse(BaseModel):
    doc_hash: str


class OtpRequest(BaseModel):
    setter_id: str = Field(max_length=8)


class OtpResponse(BaseModel):
    txn_id: str
    expires_at: str
    demo_otp: str | None


class SignRequest(BaseModel):
    txn_id: str = Field(max_length=64)
    otp: str = Field(max_length=16)
    doc_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class Cert(BaseModel):
    cert_id: str
    setter_id: str
    pub_b64: str
    issued_at: str
    expires_at: str
    issuer: str
    issuer_sig_b64: str


class SignResponse(BaseModel):
    signature_b64: str
    signed_at: str
    cert: Cert


class SubmitRequest(BaseModel):
    question: QuestionIn
    signature_b64: str = Field(max_length=200)
    cert_id: str = Field(max_length=64)
    signed_at: str = Field(max_length=40)


class SubmitResponse(BaseModel):
    question_id: str
    status: str


class VerifyResponse(BaseModel):
    valid: bool
    setter_id: str
    cert_id: str
    signed_at: str
