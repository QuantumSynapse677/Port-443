"""Prepare the whole demo with one command (from backend/):

    venv/Scripts/python.exe -m scripts.demo_setup [--minutes 5] [--yes] [--inprocess-time]

Resets data/ and keystore/, seeds the bank, generates papers with a fresh secret seed, commits the ledger,
provisions the main exam with T = now + minutes, warms the leak tracer and calibrates it if needed.
"""

import argparse
import os
import sys
import time
from datetime import timedelta
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
START_HINT = "venv/Scripts/python.exe -m uvicorn timeserver.main:app --port 8001   (from backend/)"


def _reset(*folders: Path) -> None:
    for folder in folders:
        folder.mkdir(parents=True, exist_ok=True)
        for item in folder.iterdir():
            if item.name == ".gitkeep":
                continue
            if item.is_dir():
                import shutil

                shutil.rmtree(item)
            else:
                item.unlink()


def _time_server_ok(url: str) -> bool:
    import httpx

    try:
        return httpx.get(f"{url}/time/identity", timeout=3).status_code == 200
    except httpx.HTTPError:
        return False


def _steps(minutes: float) -> tuple[list[tuple[str, float]], dict]:
    from app.core.db import init_db
    from app.core.models import utcnow
    from app.modules.bank import service as bank
    from app.modules.ledger import service as ledger
    from app.modules.papers import service as papers
    from app.modules.trace import calibrate, index
    from app.modules.vault import lock, service as vault, timeclient

    timings, info = [], {}

    def step(name, fn):
        started = time.perf_counter()
        out = fn()
        timings.append((name, time.perf_counter() - started))
        print(f"  ok  {name:<34}{timings[-1][1]:6.1f} s")
        return out

    step("create database", init_db)
    info["bank"] = step("seed and eSign the bank (seed 7)", lambda: bank.seed_bank(7))
    info["papers"] = step("generate 500 papers (secret seed)", lambda: papers.generate_all())
    info["ledger"] = step("commit the assignment ledger", ledger.commit)
    T = lock.iso_z(utcnow() + timedelta(minutes=minutes))
    info["exam"] = step(f"seal all papers (T in {minutes:g} min)", lambda: vault.provision(T))
    step("show T on the time server", lambda: timeclient._client().post("/time/admin/schedule", json={"exam_id": info["exam"]["exam_id"], "T": info["exam"]["T"]}))
    step("warm the leak tracer", lambda: (index.reload(), index.tfidf(), index.bank_embeddings(), index.forensic()))
    from app.core import config

    if not (config.DATA_DIR / "trace_calibration.json").exists():
        info["calibration"] = step("calibrate the tracer", lambda: calibrate.calibrate(400, 3))
    return timings, info


def _summary(timings, info) -> None:
    from datetime import datetime, timezone

    from sqlalchemy import func, select

    from app.core.db import SessionLocal
    from app.core.models import Centre

    with SessionLocal() as db:
        online = db.scalar(select(func.count()).select_from(Centre).where(Centre.online.is_(True)))
        offline = db.scalar(select(func.count()).select_from(Centre).where(Centre.online.is_(False)))
    T = datetime.fromisoformat(info["exam"]["T"].replace("Z", "+00:00"))
    ist = T.astimezone(timezone(timedelta(hours=5, minutes=30)))
    print(f"\nTotal {sum(t for _, t in timings):.1f} s")
    print(f"Seed commitment : {info['papers']['seed_commitment']}")
    print(f"Ledger root     : {info['ledger']['root_hex']}")
    print(f"Exam T          : {ist:%Y-%m-%d %H:%M:%S} IST  ({info['exam']['T']} UTC)")
    print(f"Counts          : {info['bank']['questions']} questions, {info['papers']['papers']} papers, "
          f"{online} centres online, {offline} offline")
    print("\nNext: start the API (venv/Scripts/python.exe -m uvicorn app.main:app --port 8000) and the frontend "
          "(npm --prefix ../frontend run dev), open http://localhost:5173, then run venv/Scripts/python.exe -m scripts.demo_release")


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare the Ghost Paper demo.")
    parser.add_argument("--minutes", type=float, default=5)
    parser.add_argument("--yes", action="store_true", help="do not ask before deleting data/ and keystore/")
    parser.add_argument("--inprocess-time", action="store_true", help="run the time server inside this process (rehearsals only)")
    args = parser.parse_args()
    if args.inprocess_time:
        os.environ["GHOST_TIMESERVER_URL"] = "inprocess"
    from app.core import config

    if not args.yes and input(f"This deletes everything in {config.DATA_DIR} and {config.KEYSTORE_DIR}. Continue? [y/N] ").strip().lower() != "y":
        print("Cancelled.")
        return 1
    if config.TIMESERVER_URL != "inprocess" and not _time_server_ok(config.TIMESERVER_URL):
        print(f"The time server is not running at {config.TIMESERVER_URL}. Start it first:\n  {START_HINT}")
        return 1
    _reset(config.DATA_DIR, config.KEYSTORE_DIR)
    print("Preparing the demo:")
    timings, info = _steps(args.minutes)
    _summary(timings, info)
    return 0


if __name__ == "__main__":
    sys.exit(main())
