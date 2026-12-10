"""Database tables (CLAUDE.md section 7).

Rules:
- No secrets here: only public keys, ciphertext, signatures and public records.
- Every datetime is stored as NAIVE UTC. Always create them with utcnow() and compare
  against utcnow(); SQLite does not keep time zones, so mixing aware and naive breaks.
"""

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


def utcnow() -> datetime:
    """Current time as naive UTC, the only datetime form stored in the database."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


# --- M1: setters, eSign certificates, questions ------------------------------

class Setter(Base):
    __tablename__ = "setters"
    id: Mapped[str] = mapped_column(String(8), primary_key=True)  # S01..S40
    name: Mapped[str] = mapped_column(String(100))
    vid_token: Mapped[str] = mapped_column(String(64), unique=True)  # random token, never an Aadhaar number
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class EsignCert(Base):
    __tablename__ = "esign_certs"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    setter_id: Mapped[str] = mapped_column(ForeignKey("setters.id"), index=True)
    pub: Mapped[bytes] = mapped_column(LargeBinary)
    issued_at: Mapped[datetime] = mapped_column(DateTime)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    issuer_sig: Mapped[bytes] = mapped_column(LargeBinary)


class Question(Base):
    __tablename__ = "questions"
    id: Mapped[str] = mapped_column(String(8), primary_key=True)  # Q0001..Q3000
    topic: Mapped[int] = mapped_column(Integer, index=True)  # 0..9
    setter_id: Mapped[str] = mapped_column(ForeignKey("setters.id"), index=True)
    text: Mapped[str] = mapped_column(Text)
    options_json: Mapped[str] = mapped_column(Text)
    answer_index: Mapped[int] = mapped_column(Integer)
    difficulty_b: Mapped[float] = mapped_column(Float)
    is_template: Mapped[bool] = mapped_column(Boolean, default=False)
    template_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_hash: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    signature: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    cert_id: Mapped[str | None] = mapped_column(ForeignKey("esign_certs.id"), nullable=True)
    signed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending | accepted | rejected


# --- M2 / M3: centres, papers, sealed papers ---------------------------------

class Centre(Base):
    __tablename__ = "centres"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)  # 1..500
    name: Mapped[str] = mapped_column(String(120))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    online: Mapped[bool] = mapped_column(Boolean, default=True)
    device_pub: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="sealed")  # sealed | released | opened


class Paper(Base):
    __tablename__ = "papers"
    id: Mapped[str] = mapped_column(String(8), primary_key=True)  # P0001..P0500
    exam_id: Mapped[str] = mapped_column(String(32), index=True)
    seed_commitment: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class SealedPaper(Base):
    __tablename__ = "sealed_papers"
    centre_id: Mapped[int] = mapped_column(ForeignKey("centres.id"), primary_key=True)
    paper_id: Mapped[str] = mapped_column(ForeignKey("papers.id"))
    nonce: Mapped[bytes] = mapped_column(LargeBinary)
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    manifest_sig: Mapped[bytes] = mapped_column(LargeBinary)


# --- M3: trustees, approvals, release counters -------------------------------

class Trustee(Base):
    __tablename__ = "trustees"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)  # 1..5
    name: Mapped[str] = mapped_column(String(100))
    pub: Mapped[bytes] = mapped_column(LargeBinary)


class Approval(Base):
    __tablename__ = "approvals"
    __table_args__ = (UniqueConstraint("trustee_id", "nonce", name="uq_approval_nonce"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    exam_id: Mapped[str] = mapped_column(String(32), index=True)
    trustee_id: Mapped[int] = mapped_column(ForeignKey("trustees.id"))
    nonce: Mapped[str] = mapped_column(String(64))
    issued_at: Mapped[datetime] = mapped_column(DateTime)
    payload: Mapped[str] = mapped_column(Text)  # canonical JSON that was signed
    signature: Mapped[bytes] = mapped_column(LargeBinary)
    accepted: Mapped[bool] = mapped_column(Boolean, default=False)


class ReleaseCounter(Base):
    __tablename__ = "release_counters"
    centre_id: Mapped[int] = mapped_column(ForeignKey("centres.id"), primary_key=True)
    last_counter: Mapped[int] = mapped_column(Integer, default=0)


# --- M4: SMS gateway and ledger ----------------------------------------------

class SmsMessage(Base):
    __tablename__ = "sms_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    centre_id: Mapped[int] = mapped_column(ForeignKey("centres.id"), index=True)
    payload: Mapped[bytes] = mapped_column(LargeBinary)
    bytes: Mapped[int] = mapped_column(Integer)
    sent_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Ledger(Base):
    __tablename__ = "ledger"
    exam_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    root: Mapped[bytes] = mapped_column(LargeBinary)
    signature: Mapped[bytes] = mapped_column(LargeBinary)
    committed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class LedgerLeaf(Base):
    __tablename__ = "ledger_leaves"
    __table_args__ = (UniqueConstraint("exam_id", "centre_id", name="uq_leaf_centre"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    exam_id: Mapped[str] = mapped_column(String(32), index=True)
    centre_id: Mapped[int] = mapped_column(ForeignKey("centres.id"))
    paper_id: Mapped[str] = mapped_column(String(8))
    salt: Mapped[bytes] = mapped_column(LargeBinary)
    leaf_hash: Mapped[bytes] = mapped_column(LargeBinary)
    leaf_index: Mapped[int] = mapped_column(Integer)


# --- M5: printed copies and printer receipts ---------------------------------

class Copy(Base):
    __tablename__ = "copies"
    copy_id: Mapped[str] = mapped_column(String(16), primary_key=True)  # "001-004"
    centre_id: Mapped[int] = mapped_column(ForeignKey("centres.id"), index=True)
    seat_no: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Receipt(Base):
    __tablename__ = "receipts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    printer_id: Mapped[str] = mapped_column(String(32))
    copy_ids_json: Mapped[str] = mapped_column(Text)
    signature: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# --- M0: audit log -----------------------------------------------------------

class AuditLog(Base):
    __tablename__ = "audit_log"
    seq: Mapped[int] = mapped_column(Integer, primary_key=True)
    ts: Mapped[str] = mapped_column(String(32))  # ISO 8601 UTC, part of the hashed entry
    actor: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(128))
    outcome: Mapped[str] = mapped_column(String(16))  # ok | blocked
    detail_json: Mapped[str] = mapped_column(Text)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64), unique=True)
