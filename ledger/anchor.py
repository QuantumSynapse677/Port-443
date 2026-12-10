"""Anchor checkpoints somewhere we don't control (owner: P4; stretch). Blueprint 4.3.

Minimum: copy every signed checkpoint to all 5 trustees.
Stretch: OpenTimestamps (free, anchored to Bitcoin) or an RFC 3161 timestamp service.
"""


def anchor(checkpoint: dict) -> dict:
    """Return where the checkpoint now lives, e.g. {"trustees": 5, "ots": "<receipt path>"}."""
    raise NotImplementedError("P4")
