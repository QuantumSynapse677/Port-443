"""Shamir secret sharing, 3 of 5 (owner: P2). Blueprint 4.2.

Shares are (index 1..n, bytes the same length as the secret), so three shares of a 32-byte
secret take 3 x 33 bytes in the release code. Either use pycryptodome's Shamir on two
16-byte halves (same indices for both halves), or per-byte Shamir over GF(256).
"""
from common import config


def split(secret: bytes, k: int = config.THRESHOLD, n: int = config.N_TRUSTEES) -> list[tuple[int, bytes]]:
    raise NotImplementedError("P2")


def combine(shares: list[tuple[int, bytes]]) -> bytes:
    """Rebuild the secret from any k shares. Fewer than k must not give the secret."""
    raise NotImplementedError("P2")
