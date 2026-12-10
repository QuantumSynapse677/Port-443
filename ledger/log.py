"""Append-only, hash-chained audit log (owner: P4). Blueprint 4.3; entry format in docs/schemas.md.

Each entry's prev_hash is the previous entry's hash, so editing or deleting any entry
breaks the chain right after it.
"""
import hashlib
import json
from pathlib import Path

from common import config
from common.schemas import LedgerEntry

LEDGER = config.DATA / "ledger.jsonl"


def entry_hash(entry: LedgerEntry) -> str:
    """SHA-256 hex of the entry's canonical JSON, leaving out "sig"."""
    body = {k: v for k, v in entry.items() if k != "sig"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def append(entry_type: str, actor: str, data: bytes, path: Path = LEDGER) -> LedgerEntry:
    """Add one entry: seq from 0, ISO timestamp in IST, data_hash = SHA-256 hex of data,
    prev_hash = hash of the last entry (64 zeros for the first). Returns the entry."""
    raise NotImplementedError("P4")


def read(path: Path = LEDGER) -> list[LedgerEntry]:
    raise NotImplementedError("P4")


def check_chain(entries: list[LedgerEntry]) -> list[int]:
    """The seq of every entry whose prev_hash doesn't match the hash of the entry before it."""
    raise NotImplementedError("P4")
