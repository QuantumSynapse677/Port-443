"""Seat hint: which seat's printed question order best matches the leak's order (needs M5's seat_order)."""

import importlib

from app.core.errors import SecurityViolation
from app.modules.trace import index, settings


def seat_hint(centre_id: int, ordered_qids: list[str]) -> tuple[dict | None, str | None]:
    """(hint or None, evidence line or None). ordered_qids: matched questions of the best paper in leak order."""
    if len(ordered_qids) < 10:
        return None, None
    try:
        printing = importlib.import_module("app.modules.printing.service")
    except ModuleNotFoundError as exc:
        if exc.name not in ("app.modules.printing.service", "app.modules.printing"):
            raise
        return None, "Seat analysis needs the print module."
    from scipy.stats import kendalltau

    taus = {}
    try:
        for seat in range(1, settings.get("SEATS_PER_CENTRE") + 1):
            order = printing.seat_order(centre_id, seat)
            rank = {q: i for i, q in enumerate(order)}
            common = [q for q in ordered_qids if q in rank]
            if len(common) >= 10:
                taus[seat] = float(kendalltau(range(len(common)), [rank[q] for q in common]).statistic)
    except SecurityViolation as exc:
        if exc.code.value == "TOO_EARLY":
            return None, "Seat analysis is available after exam time."
        raise
    ranked = sorted(taus.items(), key=lambda kv: -kv[1])
    if not ranked:
        return None, None
    best_seat, best = ranked[0]
    second = ranked[1][1] if len(ranked) > 1 else -1.0
    if best >= settings.get("SEAT_TAU_MIN") and best - second >= settings.get("SEAT_TAU_GAP"):
        return ({"centre_id": centre_id, "seat_no": best_seat, "kendall_tau": round(best, 3)},
                f"The leak's question order matches seat {best_seat} at centre {centre_id} (Kendall tau {best:.2f}).")
    return None, f"No seat's question order stands out (best Kendall tau {best:.2f})."
