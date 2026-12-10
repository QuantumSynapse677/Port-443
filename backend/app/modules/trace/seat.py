"""Seat hint: which seat's printed question order best matches the leak's order (needs M5's seat orders)."""

import importlib
import time

from app.core.errors import SecurityViolation
from app.modules.trace import settings

_time_server_down_until = 0.0  # a refused connection is slow on Windows, so remember it for a minute


def _orders(centre_id: int):
    """{seat: [qids]} from the print module, or (None, reason) when seat analysis is not possible."""
    global _time_server_down_until
    try:
        printing = importlib.import_module("app.modules.printing.service")
    except ModuleNotFoundError as exc:
        if exc.name not in ("app.modules.printing.service", "app.modules.printing"):
            raise
        return None, "Seat analysis needs the print module."
    from app.modules.vault.timeclient import TimeServerUnavailable

    if time.monotonic() < _time_server_down_until:
        return None, "Seat analysis needs the time server."
    try:
        return printing.seat_orders(centre_id, settings.get("SEATS_PER_CENTRE")), None
    except SecurityViolation as exc:  # seat analysis is auxiliary: it must never break a trace
        if exc.code.value == "TOO_EARLY":
            return None, "Seat analysis is available after exam time."
        return None, f"Seat analysis is not available ({exc.code.value})."
    except TimeServerUnavailable:
        _time_server_down_until = time.monotonic() + 60
        return None, "Seat analysis needs the time server."
    except (KeyError, FileNotFoundError):
        return None, "Seat analysis is not available: this centre's paper is not sealed for the main exam."


def seat_hint(centre_id: int, ordered_qids: list[str]) -> tuple[dict | None, str | None]:
    """(hint or None, evidence line or None). ordered_qids: matched questions of the best paper in leak order."""
    if len(ordered_qids) < 10:
        return None, None
    orders, reason = _orders(centre_id)
    if orders is None:
        return None, reason
    from scipy.stats import kendalltau

    taus = {}
    for seat, order in orders.items():
        rank = {q: i for i, q in enumerate(order)}
        common = [q for q in ordered_qids if q in rank]
        if len(common) >= 10:
            taus[seat] = float(kendalltau(range(len(common)), [rank[q] for q in common]).statistic)
    ranked = sorted(taus.items(), key=lambda kv: -kv[1])
    if not ranked:
        return None, None
    best_seat, best = ranked[0]
    second = ranked[1][1] if len(ranked) > 1 else -1.0
    if best >= settings.get("SEAT_TAU_MIN") and best - second >= settings.get("SEAT_TAU_GAP"):
        return ({"centre_id": centre_id, "seat_no": best_seat, "kendall_tau": round(best, 3)},
                f"The leak's question order matches seat {best_seat} at centre {centre_id} (Kendall tau {best:.2f}).")
    return None, f"No seat's question order stands out (best Kendall tau {best:.2f})."
