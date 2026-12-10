"""Attack console: each attack runs in a subprocess against a sandbox copy; the live state is never touched.
One entry per attack goes into the MAIN audit log."""

import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import func, select

from app.core import audit, config
from app.core.db import SessionLocal
from app.core.models import Ledger, Question
from app.modules.attacks import catalog, sandbox
from app.modules.vault import registry


class NotReady(Exception):
    pass


def _bank_seeded() -> bool:
    with SessionLocal() as db:
        return bool(db.scalar(select(func.count()).select_from(Question)))


def _papers_generated() -> bool:
    return (config.DATA_DIR / "forensic_index.bin").exists()


def _ledger_committed() -> bool:
    with SessionLocal() as db:
        return db.get(Ledger, config.EXAM_ID) is not None


def _exam_provisioned() -> bool:
    return config.EXAM_ID in registry.list_exams()


def preconditions() -> dict:
    checks = {"bank seeded": _bank_seeded, "papers generated": _papers_generated,
              "ledger committed": _ledger_committed, "main exam provisioned": _exam_provisioned}
    missing = [name for name, fn in checks.items() if not fn()]
    return {"ready": not missing, "missing": missing}


def list_attacks() -> list[dict]:
    return [{k: a[k] for k in ("id", "title", "description", "category", "expected_code")} for a in catalog.ATTACKS]


def _subprocess(attack_id: str, box) -> dict:
    env = {**os.environ, "GHOST_DATA_DIR": str(box / "data"), "GHOST_KEYSTORE_DIR": str(box / "keystore"),
           "GHOST_DB_URL": f"sqlite:///{(box / 'data' / 'ghost.db').as_posix()}", "GHOST_TIMESERVER_URL": "inprocess",
           "PYTHONUTF8": "1", "PYTHONWARNINGS": "ignore"}
    proc = subprocess.run([sys.executable, "-m", "app.modules.attacks.runner", attack_id], cwd=config.BACKEND_DIR, env=env,
                          timeout=60, capture_output=True, text=True)
    lines = [line for line in proc.stdout.splitlines() if line.startswith("{")]
    if proc.returncode != 0 or not lines:
        raise RuntimeError((proc.stderr or proc.stdout).strip().splitlines()[-1] if (proc.stderr or proc.stdout) else "no output")
    return json.loads(lines[-1])


def run_attack(attack_id: str) -> dict:
    """AttackResult. A crash or timeout is reported honestly as not blocked."""
    if attack_id not in catalog.BY_ID:
        raise KeyError(attack_id)
    started = time.perf_counter()
    box = sandbox.create_sandbox()
    try:
        out = _subprocess(attack_id, box)
    except (subprocess.TimeoutExpired, RuntimeError, ValueError) as exc:
        out = {"attack_id": attack_id, "blocked": False, "code": None, "reason": f"attack runner failed: {exc}",
               "check": "", "sandbox_audit_seq": None, "steps": []}
    finally:
        sandbox.destroy_sandbox(box)
    seq = audit.log("attack-console", f"attack:{attack_id}", "blocked" if out["blocked"] else "ok",
                    {"code": out["code"], "reason": out["reason"], "check": out["check"], "sandbox_audit_seq": out["sandbox_audit_seq"]})
    return {"attack_id": attack_id, "title": catalog.BY_ID[attack_id]["title"], "blocked": out["blocked"], "code": out["code"],
            "reason": out["reason"], "check": out["check"], "audit_seq": seq,
            "duration_ms": round((time.perf_counter() - started) * 1000, 1), "steps": out.get("steps", [])}


def run_all(max_workers: int = 4) -> dict:
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        results = list(pool.map(run_attack, [a["id"] for a in catalog.ATTACKS]))
    attacks = [r for r in results if catalog.BY_ID[r["attack_id"]]["category"] != "control"]
    control = [r for r in results if catalog.BY_ID[r["attack_id"]]["category"] == "control"]
    return {"results": results, "blocked": sum(r["blocked"] for r in attacks), "total": len(attacks),
            "control_ok": all(not r["blocked"] and not r["reason"].startswith("attack runner failed") for r in control),
            "seconds": round(time.perf_counter() - started, 1)}
