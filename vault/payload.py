"""The offline release code: 112 bytes, under the 200-byte limit (owner: P2).
Blueprint 4.2; byte layout in docs/schemas.md.
"""
import base64
import hashlib
import struct

from common import config

VERSION = 1
HEADER = struct.Struct("!BIHBIB")  # version, exam, centre, variant, not_before_min, trustee bitmap: 13 bytes
SHARE_LEN = 1 + 32                 # trustee index + 32-byte share
CODE_LEN = HEADER.size + config.THRESHOLD * SHARE_LEN  # 112
assert CODE_LEN <= config.MAX_OFFLINE_PAYLOAD


def exam_number(exam_id: str) -> int:
    """The 4-byte exam field: the first 4 bytes of SHA-256(exam_id)."""
    return int.from_bytes(hashlib.sha256(exam_id.encode()).digest()[:4], "big")


def encode(exam: int, centre: int, variant: int, not_before_min: int,
           shares: list[tuple[int, bytes]]) -> bytes:
    """Pack exactly THRESHOLD shares into CODE_LEN bytes. Bitmap bit j-1 marks trustee j."""
    raise NotImplementedError("P2: HEADER.pack(...), then each share as its index byte + 32 bytes")


def decode(code: bytes) -> dict:
    """Inverse of encode: {version, exam, centre, variant, not_before_min, trustees, shares}.
    Rejects a wrong length or version."""
    raise NotImplementedError("P2")


def to_text(code: bytes) -> str:
    """Base64 for SMS: 112 bytes become 152 characters, one GSM-7 message."""
    return base64.b64encode(code).decode("ascii")


def from_text(text: str) -> bytes:
    return base64.b64decode(text.strip(), validate=True)
