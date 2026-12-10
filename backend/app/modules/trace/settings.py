"""Leak tracer tunables, read from the environment at call time (GHOST_TRACE_<NAME>)."""

import json
import os

from app.core import config

DEFAULTS = {"ACCEPT_THRESHOLD": 0.55, "EPSILON": 0.20, "NUMERIC_KAPPA": 5.0, "COMPLEXITY_PENALTY": 2.0,
            "TOP_SINGLE": 50, "TOP_PAIR": 15, "TOP_TRIPLE": 10, "FABRICATED_MATCH_FRACTION": 0.30,
            "MIN_CONFIDENCE": 0.50, "SEAT_TAU_MIN": 0.60, "SEAT_TAU_GAP": 0.20, "SEATS_PER_CENTRE": 30,
            # Our addition: each paper of a mixed hypothesis must explain this share of matched items on its own,
            # so up to 20% decoys from one other paper (a framing attempt) cannot pass as a second source.
            "MIX_MIN_SHARE": 0.25}


def get(name: str):
    default = DEFAULTS[name]
    raw = os.getenv(f"GHOST_TRACE_{name}")
    if raw is not None:
        return type(default)(raw)
    if name == "ACCEPT_THRESHOLD":
        path = config.DATA_DIR / "trace_calibration.json"
        if path.exists():
            return float(json.loads(path.read_text(encoding="utf-8"))["threshold"])
    return default


def embeddings_mode() -> str:
    return os.getenv("GHOST_TRACE_EMBEDDINGS", "auto").strip().lower()


def investigator_token() -> str:
    return os.getenv("GHOST_INVESTIGATOR_TOKEN", "demo-investigator")
