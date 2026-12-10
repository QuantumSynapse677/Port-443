"""Merkle trees, RFC 6962 style (owner: P4). Blueprint 4.3.

leaf = SHA256(0x00 || data), node = SHA256(0x01 || left || right). The different prefixes
stop anyone passing off a leaf as an inner node.
"""
import hashlib


def leaf_hash(data: bytes) -> bytes:
    return hashlib.sha256(b"\x00" + data).digest()


def node_hash(left: bytes, right: bytes) -> bytes:
    return hashlib.sha256(b"\x01" + left + right).digest()


def root(leaves: list[bytes]) -> bytes:
    """Root over raw leaf data (each hashed with leaf_hash). Must handle odd counts."""
    raise NotImplementedError("P4")


def proof(leaves: list[bytes], index: int) -> list[tuple[str, bytes]]:
    """Sibling hashes from the leaf upwards, each tagged "L" or "R" for the sibling's side."""
    raise NotImplementedError("P4")


def verify(leaf: bytes, path: list[tuple[str, bytes]], expected_root: bytes) -> bool:
    raise NotImplementedError("P4")
