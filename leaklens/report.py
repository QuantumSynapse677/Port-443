"""Plain-language confidence and the Leak Lab report (owner: P3). Blueprint 4.4."""
from common.schemas import LeakReport

# Estimative language adapted from US ICD 203: the lowest probability each phrase covers.
VERBAL = [
    (0.95, "almost certain"),
    (0.80, "very likely"),
    (0.55, "likely"),
    (0.45, "roughly even chance"),
    (0.20, "unlikely"),
    (0.05, "very unlikely"),
    (0.0, "almost no chance"),
]


def verbal(p: float) -> str:
    return next(phrase for floor, phrase in VERBAL if p >= floor)


def render(report: LeakReport) -> str:
    """Markdown for the Leak Lab page and the CLI: a one-sentence verdict, the top hypotheses
    with p and verbal(p), stage, timing check, evidence table, fragility and recommendation."""
    raise NotImplementedError("P3")
