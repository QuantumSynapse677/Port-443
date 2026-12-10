"""Simulated device keystores (CLAUDE.md section 4).

Each simulated device (setter, trustee, centre, system, timeserver, printer) keeps its
secrets in keystore/<role>/<id>.json, never in the server database.

bytes values are stored as {"__b64__": "..."} and come back as bytes on load,
so callers can save and load dicts that mix bytes, str, numbers, lists and dicts.
"""

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from app.core import config
from app.core.crypto import b64d, b64e

_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _encode(value: Any) -> Any:
    if isinstance(value, (bytes, bytearray)):
        return {"__b64__": b64e(bytes(value))}
    if isinstance(value, dict):
        return {str(k): _encode(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_encode(v) for v in value]
    return value


def _decode(value: Any) -> Any:
    if isinstance(value, dict):
        if set(value) == {"__b64__"}:
            return b64d(value["__b64__"])
        return {k: _decode(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_decode(v) for v in value]
    return value


def path(role: str, id: str | int) -> Path:
    """File path for a device's secrets. Rejects unknown roles and unsafe ids (no path traversal)."""
    if role not in config.KEYSTORE_ROLES:
        raise ValueError(f"Unknown keystore role {role!r}; allowed: {config.KEYSTORE_ROLES}")
    key = str(id)
    if not _ID_PATTERN.fullmatch(key):
        raise ValueError(f"Unsafe keystore id {key!r}; use letters, digits, '_' or '-'.")
    return config.KEYSTORE_DIR / role / f"{key}.json"


def exists(role: str, id: str | int) -> bool:
    return path(role, id).exists()


def save(role: str, id: str | int, data: dict[str, Any]) -> None:
    """Atomic write: a crash mid-write never leaves a half-written key file."""
    target = path(role, id)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=f".{target.stem}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(_encode(data), fh, indent=2, sort_keys=True)
        os.replace(tmp, target)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def load(role: str, id: str | int) -> dict[str, Any]:
    target = path(role, id)
    if not target.exists():
        raise FileNotFoundError(f"No keystore entry for {role}/{id}.")
    with target.open(encoding="utf-8") as fh:
        return _decode(json.load(fh))
