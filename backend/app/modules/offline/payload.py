"""The 158-byte release bundle, identical for online and offline centres (CLAUDE.md section 6).

Body, 94 bytes big-endian: version u8 | exam_no u32 | centre_id u16 | counter u32 |
3 x (trustee_index u8 + wrapped share 16 bytes) | sk_T 32. Bundle = body + Ed25519 signature (64 bytes).
"""

import struct

from app.core import config, crypto
from app.core.errors import SecurityViolation, ViolationCode

VERSION = 1
HEAD = struct.Struct(">BIHI")  # 11 bytes
SHARE = struct.Struct(">B16s")  # 17 bytes
BODY_LEN = HEAD.size + 3 * SHARE.size + 32  # 94
BUNDLE_LEN = BODY_LEN + 64  # 158


def exam_no(exam_id: str) -> int:
    return int.from_bytes(crypto.sha256(exam_id)[:4], "big")


def encode(fields: dict, release_priv: bytes) -> bytes:
    """fields: exam_no, centre_id, counter, shares [(j, w16)] x 3, sk_t (32 bytes)."""
    shares = fields["shares"]
    if len(shares) != 3 or any(len(w) != 16 for _, w in shares) or len(fields["sk_t"]) != 32:
        raise ValueError("a bundle needs exactly 3 shares of 16 bytes and a 32-byte sk_T")
    body = HEAD.pack(VERSION, fields["exam_no"], fields["centre_id"], fields["counter"])
    body += b"".join(SHARE.pack(j, w) for j, w in shares) + fields["sk_t"]
    return body + crypto.sign(release_priv, body)


def decode(bundle: bytes) -> dict:
    """Parse only; the caller checks the signature. Raises PAYLOAD_TOO_LARGE or BAD_SIGNATURE (malformed)."""
    if len(bundle) > config.MAX_OFFLINE_PAYLOAD_BYTES:
        raise SecurityViolation(ViolationCode.PAYLOAD_TOO_LARGE, f"Bundle is {len(bundle)} bytes; the limit is "
                                f"{config.MAX_OFFLINE_PAYLOAD_BYTES}.", {"bytes": len(bundle)})
    if len(bundle) != BUNDLE_LEN or bundle[0] != VERSION:
        raise SecurityViolation(ViolationCode.BAD_SIGNATURE, "Malformed release bundle.", {"bytes": len(bundle)})
    version, exam, centre, counter = HEAD.unpack_from(bundle, 0)
    shares = [SHARE.unpack_from(bundle, HEAD.size + i * SHARE.size) for i in range(3)]
    return {"version": version, "exam_no": exam, "centre_id": centre, "counter": counter, "shares": shares,
            "sk_t": bundle[BODY_LEN - 32:BODY_LEN], "body": bundle[:BODY_LEN], "signature": bundle[BODY_LEN:]}


FIELDS = [("version", 0, 1), ("exam_no", 1, 4), ("centre_id", 5, 2), ("counter", 7, 4), ("share_1", 11, 17),
          ("share_2", 28, 17), ("share_3", 45, 17), ("sk_T", 62, 32), ("signature", 94, 64)]


def describe(bundle: bytes) -> dict:
    """Byte layout for display. A binary SMS carries 140 bytes alone, or 134 per part when concatenated."""
    n = len(bundle)
    segments = 1 if n <= 140 else -(-n // 134)
    return {"bytes": n, "limit": config.MAX_OFFLINE_PAYLOAD_BYTES, "segments": segments,
            "fields": [{"name": name, "offset": off, "length": ln, "hex": bundle[off:off + ln].hex()} for name, off, ln in FIELDS]}
