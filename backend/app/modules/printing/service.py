"""Print station public functions (M5). The leak tracer imports seat_order and seat_orders from here."""

from sqlalchemy import select

from app.core import audit
from app.core.db import SessionLocal
from app.core.models import Copy, utcnow
from app.modules.printing.pdf import qr_png, render_pdf  # noqa: F401  (re-exported)
from app.modules.printing.receipt import sign_receipt, verify_receipt  # noqa: F401
from app.modules.printing.scan import verify_qr  # noqa: F401
from app.modules.printing.shuffle import copy_id, seat_layout, seat_order, seat_orders  # noqa: F401
from app.modules.printing.verify import verify_before_print


def make_copies(centre_id: int, seats: int) -> list[str]:
    """Verify before print, then issue one copy per seat (idempotent: existing copies are kept)."""
    verify_before_print(centre_id)
    ids = [copy_id(centre_id, s) for s in range(1, seats + 1)]
    with SessionLocal() as db:
        existing = set(db.scalars(select(Copy.copy_id).where(Copy.centre_id == centre_id)).all())
        db.add_all(Copy(copy_id=cid, centre_id=centre_id, seat_no=s, created_at=utcnow())
                   for s, cid in enumerate(ids, start=1) if cid not in existing)
        db.commit()
    audit.log("print-station", "copies", "ok", {"centre": centre_id, "seats": seats})
    return ids


def list_copies(centre_id: int) -> list[dict]:
    with SessionLocal() as db:
        rows = db.scalars(select(Copy).where(Copy.centre_id == centre_id).order_by(Copy.seat_no)).all()
    return [{"copy_id": r.copy_id, "seat_no": r.seat_no} for r in rows]
