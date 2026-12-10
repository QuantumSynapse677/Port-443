"""Centre credentials and signing keys (owner: P2). Blueprint 4.2.

Centre key: X25519. The private key is stored encrypted under Argon2id of both PINs
(superintendent and observer: a two-person rule). Production would use a TPM or smart card.
Signing keys for the authority and each trustee: Ed25519.
"""


def new_centre_keypair() -> tuple[bytes, bytes]:
    """Return (private, public), raw 32 bytes each."""
    raise NotImplementedError("P2: cryptography's X25519PrivateKey")


def lock_private_key(sk: bytes, pin_a: str, pin_b: str) -> bytes:
    """AES-GCM-encrypt sk under Argon2id(pin_a, a separator byte, pin_b; random salt).
    Salt and nonce travel inside the returned blob."""
    raise NotImplementedError("P2")


def unlock_private_key(blob: bytes, pin_a: str, pin_b: str) -> bytes:
    """Inverse of lock_private_key. Raises if either PIN is wrong."""
    raise NotImplementedError("P2")


def new_signing_keypair() -> tuple[bytes, bytes]:
    """Ed25519 (private, public), raw bytes."""
    raise NotImplementedError("P2")
