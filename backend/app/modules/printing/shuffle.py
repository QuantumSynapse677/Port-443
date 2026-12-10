"""Per-seat question and option orders, keyed by the centre's seat key (so nobody can predict them before T)."""

from app.core import config
from app.core.crypto import hmac256
from app.modules.papers import service as papers
from app.modules.vault import service as vault


def hmac_shuffle(items: list, key: bytes, label: str) -> list:
    """Fisher-Yates with j = int(hmac256(key, f'{label}|{i}')[:8]) % (i + 1), for i from n-1 down to 1."""
    out = list(items)
    for i in range(len(out) - 1, 0, -1):
        j = int.from_bytes(hmac256(key, f"{label}|{i}")[:8], "big") % (i + 1)
        out[i], out[j] = out[j], out[i]
    return out


def paper_qids(centre_id: int) -> list[str]:
    idx = papers.forensic_index()
    return idx["papers"][idx["assignment"][centre_id]]


def layout_with_key(qids: list[str], key: bytes, seat_no: int) -> list[dict]:
    return [{"qid": q, "option_order": hmac_shuffle([0, 1, 2, 3], key, f"opt|{seat_no}|{q}")}
            for q in hmac_shuffle(qids, key, f"seat|{seat_no}")]


def seat_layout(centre_id: int, seat_no: int) -> list[dict]:
    return layout_with_key(paper_qids(centre_id), vault.seat_key(centre_id), seat_no)


def seat_order(centre_id: int, seat_no: int) -> list[str]:
    return hmac_shuffle(paper_qids(centre_id), vault.seat_key(centre_id), f"seat|{seat_no}")


def seat_orders(centre_id: int, n_seats: int) -> dict[int, list[str]]:
    """Question orders of seats 1..n_seats with a single seat-key derivation (used by the leak tracer)."""
    key, qids = vault.seat_key(centre_id), paper_qids(centre_id)
    return {s: hmac_shuffle(qids, key, f"seat|{s}") for s in range(1, n_seats + 1)}


def copy_id(centre_id: int, seat_no: int) -> str:
    return f"{centre_id:03d}-{seat_no:03d}"


def parse_copy_id(cid: str) -> tuple[int, int]:
    c, s = cid.split("-")
    return int(c), int(s)


EXAM = config.EXAM_ID
