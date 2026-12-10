"""Crypto helpers every module uses (CLAUDE.md section 8). Do not reimplement these.

All keys are raw bytes: Ed25519 and X25519 private keys are 32 bytes, public keys 32 bytes,
Ed25519 signatures 64 bytes. AES-256-GCM uses 32-byte keys and 12-byte nonces.
"""

import base64
import hashlib
import hmac as _hmac
import json
import secrets
from datetime import date, datetime
from typing import Any

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.errors import SecurityViolation, ViolationCode

_RAW = serialization.Encoding.Raw
_RAW_PRIV = serialization.PrivateFormat.Raw
_RAW_PUB = serialization.PublicFormat.Raw
_NO_ENC = serialization.NoEncryption()


def _b(data: bytes | str) -> bytes:
    """Accept str for convenience (AAD, info labels) and encode as UTF-8."""
    return data.encode("utf-8") if isinstance(data, str) else data


# --- randomness and hashing -------------------------------------------------

def rand_bytes(n: int) -> bytes:
    """Cryptographically secure random bytes. Never use the random module for security."""
    return secrets.token_bytes(n)


def sha256(data: bytes | str) -> bytes:
    return hashlib.sha256(_b(data)).digest()


def hmac256(key: bytes, msg: bytes | str) -> bytes:
    return _hmac.new(key, _b(msg), hashlib.sha256).digest()


def hkdf(ikm: bytes, info: str, length: int = 32, salt: bytes | None = None) -> bytes:
    """HKDF-SHA256. The info label separates keys used for different purposes."""
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=_b(info)).derive(ikm)


# --- Ed25519 signatures -----------------------------------------------------

def new_ed25519() -> tuple[bytes, bytes]:
    """Returns (private_key, public_key) as raw 32-byte values."""
    priv = Ed25519PrivateKey.generate()
    return priv.private_bytes(_RAW, _RAW_PRIV, _NO_ENC), priv.public_key().public_bytes(_RAW, _RAW_PUB)


def ed25519_pub(priv: bytes) -> bytes:
    return Ed25519PrivateKey.from_private_bytes(priv).public_key().public_bytes(_RAW, _RAW_PUB)


def sign(priv: bytes, msg: bytes | str) -> bytes:
    return Ed25519PrivateKey.from_private_bytes(priv).sign(_b(msg))


def verify(pub: bytes, msg: bytes | str, sig: bytes) -> bool:
    """True only for a valid signature. Malformed keys or signatures return False, never raise."""
    try:
        Ed25519PublicKey.from_public_bytes(pub).verify(sig, _b(msg))
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


# --- X25519 key agreement (used for the time lock) --------------------------

def new_x25519() -> tuple[bytes, bytes]:
    """Returns (private_key, public_key) as raw 32-byte values."""
    priv = X25519PrivateKey.generate()
    return priv.private_bytes(_RAW, _RAW_PRIV, _NO_ENC), priv.public_key().public_bytes(_RAW, _RAW_PUB)


def x25519_pub(priv: bytes) -> bytes:
    return X25519PrivateKey.from_private_bytes(priv).public_key().public_bytes(_RAW, _RAW_PUB)


def x25519_shared(priv: bytes, pub: bytes) -> bytes:
    """Raw shared secret. Always pass it through hkdf() before using it as a key."""
    return X25519PrivateKey.from_private_bytes(priv).exchange(X25519PublicKey.from_public_bytes(pub))


# --- AES-256-GCM ------------------------------------------------------------

def aead_encrypt(key: bytes, plaintext: bytes | str, aad: bytes | str = b"") -> tuple[bytes, bytes]:
    """Returns (nonce, ciphertext). The ciphertext includes the 16-byte GCM tag."""
    nonce = rand_bytes(12)
    return nonce, AESGCM(key).encrypt(nonce, _b(plaintext), _b(aad))


def aead_decrypt(key: bytes, nonce: bytes, ct: bytes, aad: bytes | str = b"") -> bytes:
    """Raises SecurityViolation(DECRYPT_FAILED) on a wrong key, wrong AAD or any tampering."""
    try:
        return AESGCM(key).decrypt(nonce, ct, _b(aad))
    except (InvalidTag, ValueError) as exc:
        raise SecurityViolation(
            ViolationCode.DECRYPT_FAILED,
            "Decryption failed: wrong key, wrong context or tampered ciphertext.",
        ) from exc


# --- encodings --------------------------------------------------------------

def _json_default(obj: Any) -> Any:
    if isinstance(obj, (bytes, bytearray)):
        return b64e(bytes(obj))
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    raise TypeError(f"canonical_json cannot encode {type(obj).__name__}")


def canonical_json(obj: Any) -> bytes:
    """Deterministic JSON bytes for hashing and signing: sorted keys, no spaces, UTF-8.

    bytes values become standard base64 strings; datetimes become ISO 8601 strings.
    """
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=_json_default
    ).encode("utf-8")


def b64e(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def b64d(text: str) -> bytes:
    return base64.b64decode(text.encode("ascii"), validate=True)
