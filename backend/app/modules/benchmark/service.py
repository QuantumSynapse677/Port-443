"""Benchmark jobs: one background run at a time. CLI: python -m app.modules.benchmark.service --n 1000 --seed 7"""

import argparse
import json
import threading
import traceback
import uuid

from app.core import config
from app.core.models import utcnow
from app.modules.benchmark import runner

_state = {"status": "idle", "done": 0, "total": 0, "started_at": None, "error": None, "job_id": None}
_lock = threading.Lock()


class BenchmarkBusy(Exception):
    pass


def status() -> dict:
    return {k: _state[k] for k in ("status", "done", "total", "started_at", "error")}


def _work(n: int, seed: int) -> None:
    try:
        runner.run(n, seed, progress=lambda done, total: _state.update(done=done, total=total))
        _state["status"] = "done"
    except Exception as exc:  # noqa: BLE001 - reported through status
        _state.update(status="failed", error=f"{exc.__class__.__name__}: {exc}")
        traceback.print_exc()


def start(n: int = 1000, seed: int = 7) -> dict:
    with _lock:
        if _state["status"] == "running":
            raise BenchmarkBusy("A benchmark is already running.")
        job = uuid.uuid4().hex[:12]
        _state.update(status="running", done=0, total=n, started_at=utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), error=None, job_id=job)
    threading.Thread(target=_work, args=(n, seed), daemon=True).start()
    return {"job_id": job, "status": "running"}


def results() -> dict | None:
    path = config.DATA_DIR / runner.RESULTS_FILE
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def run(n: int = 1000, seed: int = 7) -> dict:
    """Synchronous run (CLI and tests)."""
    return runner.run(n, seed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the leak-tracer benchmark.")
    parser.add_argument("--n", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    out = run(args.n, args.seed)
    m = out["metrics"]
    rows = [("single top-1", m["single_top1"]), ("single top-3", m["single_top3"]), ("mixed exact", m["mixed_exact"]),
            ("mixed recall", m["mixed_recall"]), ("setter accuracy", m["setter_accuracy"]),
            ("fabricated precision", m["fabricated_precision"]), ("fabricated recall", m["fabricated_recall"]),
            ("false accusation rate", m["false_accusation_rate"]), ("framing resistance", m["framing_resistance"])]
    print(f"Benchmark n={out['n']} seed={out['seed']} embeddings={out['embeddings']} threshold={out['threshold']}")
    for name, value in rows:
        print(f"  {name:<24}{value:>8.1%}")
    print(f"  {'false accusations':<24}{m['false_accusations']:>8}")
    print(f"  {'total trace time':<24}{m['timing']['total']:>7.1f}s (mean {m['timing']['mean']:.3f}s, p95 {m['timing']['p95']:.3f}s)")
