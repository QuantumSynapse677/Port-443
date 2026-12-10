"""Shamir 3-of-5 over 16-byte secrets (PyCryptodome) and the share wrapping with the centre secret D_c."""

from app.core import config, crypto


def split(secret: bytes) -> list[tuple[int, bytes]]:
    from Crypto.Protocol.SecretSharing import Shamir

    return Shamir.split(config.TRUSTEE_THRESHOLD, config.N_TRUSTEES, secret)  # indices 1..5, 16-byte shares


def combine(shares: list[tuple[int, bytes]]) -> bytes:
    from Crypto.Protocol.SecretSharing import Shamir

    return Shamir.combine(shares)


def xor(a: bytes, b: bytes) -> bytes:
    return bytes(x ^ y for x, y in zip(a, b))


def wrap_pad(d_c: bytes, exam_id: str, centre: int, j: int) -> bytes:
    """w_cj = s_cj XOR this pad, so only a holder of D_c can unwrap trustee j's share."""
    return crypto.hkdf(d_c, f"wrap|{exam_id}|{centre}|{j}", 16)
