"""Walk the demo story on the prepared exam (from backend/, after scripts.demo_setup):

    venv/Scripts/python.exe -m scripts.demo_release [--auto] [--inprocess-time]

Press Enter between steps (or --auto). Every step calls the real code and prints what happened, blocked steps included.
Each step is a function returning a dict, so tests/test_e2e.py runs the same story.
"""

import argparse
import os
import sys
import time
from datetime import timedelta

import numpy as np


def _blocked(fn, *args):
    """Run fn; return (None, violation) if a security check stops it."""
    from app.core.errors import SecurityViolation

    try:
        return fn(*args), None
    except SecurityViolation as exc:
        return None, exc


def _approve(j: int) -> None:
    from app.core import config
    from app.modules.vault import release_service
    from app.modules.vault.trustee_device import TrusteeDevice

    a = TrusteeDevice(j).approve(config.EXAM_ID)
    release_service.submit_approval(a["payload"], a["signature"], a["shares"])


def step_status() -> dict:
    from app.modules.vault import service as vault

    s = vault.release_status()
    print(f"Exam {s['exam_id']}: {s['approvals']}/3 approvals, T in {max(0, s['seconds_to_T']) // 60:02d}:{max(0, s['seconds_to_T']) % 60:02d}, "
          f"{s['sealed']} papers sealed ({s['online_total']} online, {s['offline_total']} offline centres)")
    return s


def step_two_trustees() -> dict:
    from app.modules.vault import release_service

    _approve(1)
    _approve(2)
    _, exc = _blocked(release_service.build_bundle, 1)
    print(f"Trustees 1 and 2 approved. Release for centre 1 -> {'BLOCKED ' + exc.code.value if exc else 'released?!'}: {exc.reason if exc else ''}")
    return {"code": exc.code.value if exc else None}


def step_third_trustee() -> dict:
    from app.modules.vault import release_service

    _approve(3)
    _, exc = _blocked(release_service.build_bundle, 1)
    print(f"Trustee 3 approved. Release before T -> {'BLOCKED ' + exc.code.value if exc else 'T has already passed'}{': ' + exc.reason if exc else ''}")
    return {"code": exc.code.value if exc else None}


def step_countdown() -> dict:
    from app.core.models import utcnow
    from app.modules.vault import lock, registry
    from app.core import config

    T = lock.parse_z(registry.get_exam(config.EXAM_ID)["T"])
    while (left := (T - utcnow()).total_seconds()) > -0.5:
        print(f"\r  T - {max(0, int(left)) // 60:02d}:{max(0, int(left)) % 60:02d}  ", end="", flush=True)
        time.sleep(min(1.0, max(0.1, left + 0.5)))
    print("\r  T reached: the time server now releases its key.")
    return {"T": T.isoformat()}


def _open_centre(c: int) -> dict:
    from app.modules.vault import release_service
    from app.modules.vault.centre_device import CentreDevice

    nonce, _ = release_service.issue_challenge(c)
    release_service.check_challenge(c, nonce, CentreDevice(c).answer_challenge(nonce))
    return CentreDevice(c).open_bundle(release_service.build_bundle(c))


def step_open_all() -> dict:
    from sqlalchemy import select

    from app.core import config
    from app.core.db import SessionLocal
    from app.core.models import Centre
    from app.modules.offline import service as offline, sms_gateway
    from app.modules.vault import registry

    ids = set(registry.get_exam(config.EXAM_ID)["centre_ids"])
    with SessionLocal() as db:
        online = [c.id for c in db.scalars(select(Centre).order_by(Centre.id)) if c.online and c.id in ids]
    for k, c in enumerate(online, start=1):
        _open_centre(c)
        bar = "#" * (30 * k // len(online))
        print(f"\r  online centres opened [{bar:<30}] {k}/{len(online)}", end="", flush=True)
    print()
    sms = offline.dispatch_sms()
    print(f"  SMS sent to {sms['sent']} offline centres, {sms['max_bytes']} bytes each ({sms['segments_each']} segments, limit 200)")
    opened = [offline.open_from_sms(c, sms_gateway.inbox(c)[0]["id"]) for c in sms["centre_ids"]]
    if opened:
        print(f"  all {len(opened)} offline centres opened their papers from SMS (e.g. centre {sms['centre_ids'][0]}: {opened[0]['paper_id']})")
    return {"online_opened": len(online), "sms": sms, "offline_opened": len(opened)}


def step_print() -> dict:
    from app.modules.printing import pdf, qr, service as printing

    v = printing.verify_before_print(1)
    copies = printing.make_copies(1, 30)
    receipt = printing.sign_receipt("printer-01", copies)
    page = pdf.pages("001-004")[0]
    scan = printing.verify_qr(qr.make_qr_payload(1, 4, 1, page["text"]), 4)
    print(f"  Verify before print, centre 1: manifest {v['manifest_ok']}, ledger {v['ledger_ok']}, eSign {v['questions_checked']}/90")
    print(f"  Printed {len(copies)} copies; printer receipt #{receipt['receipt_id']} signed; QR of copy 001-004 page 1: {scan['status']}")
    return {"verify": v, "copies": copies, "receipt": receipt, "scan": scan}


def step_leak(seed: int = 4) -> dict:
    from app.modules.printing import service as printing
    from app.modules.trace import index, service as trace, synth

    index.reload()
    rng = np.random.default_rng(seed)
    order = printing.seat_order(1, 4)
    items = [synth.render_question(q, 1) for q in order]
    items = [(synth.edit_words(s, 0.05, rng), o) for s, o in items]
    f = index.forensic()
    other = 2 if f["assignment"][2] != f["assignment"][1] else 3
    pool = [q for q in f["papers"][f["assignment"][other]] if q not in set(order)]
    for j, pos in enumerate(rng.choice(len(items), round(0.10 * len(items)), replace=False)):
        items[pos] = synth.invented(rng) if j % 2 == 0 else synth.render_question(pool[j], other)
    r = trace.trace_text(synth.render_text(items))
    top = r["hypotheses"][0] if r["hypotheses"] else {}
    seat = r["seat_hint"]
    print(f"  Leak traced: {r['verdict']} at {r['confidence']:.0%} -> centre(s) {top.get('centres')}"
          f"{f', seat {seat['seat_no']}' if seat else ''}")
    print(f"  {r['uncertainty_note']}")
    return r


def step_attacks() -> dict:
    from app.modules.attacks import service as attacks

    out = attacks.run_all()
    print(f"  {out['blocked']}/{out['total']} attacks blocked, control {'passed' if out['control_ok'] else 'FAILED'}, {out['seconds']} s")
    return out


def step_audit() -> dict:
    from app.core import audit

    status = audit.chain_status()
    print(f"  Audit chain {'valid' if status['valid'] else 'BROKEN'}: {status['entries']} entries")
    return status


STEPS = [("Status", step_status), ("Two trustees approve", step_two_trustees), ("Third trustee approves", step_third_trustee),
         ("Countdown to T", step_countdown), ("Open every centre", step_open_all), ("Print station", step_print),
         ("Trace a leak", step_leak), ("Attack console", step_attacks), ("Audit chain", step_audit)]


def main() -> int:
    parser = argparse.ArgumentParser(description="Walk the Ghost Paper demo story.")
    parser.add_argument("--auto", action="store_true", help="no pauses between steps")
    parser.add_argument("--inprocess-time", action="store_true", help="use an in-process time server (rehearsals only)")
    args = parser.parse_args()
    if args.inprocess_time:
        os.environ["GHOST_TIMESERVER_URL"] = "inprocess"
    os.environ.setdefault("GHOST_TRACE_EMBEDDINGS", "auto")
    started = time.perf_counter()
    for n, (title, fn) in enumerate(STEPS, start=1):
        if not args.auto:
            input(f"\n[Enter] step {n}: {title} ")
        else:
            print(f"\nStep {n}: {title}")
        fn()
    print(f"\nDemo story finished in {time.perf_counter() - started:.1f} s.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
