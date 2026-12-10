"""Exam registry in data/exams.json: public information only (T, pk_T, centres)."""

import json
import threading

from app.core import config

_lock = threading.Lock()


def _path():
    return config.DATA_DIR / "exams.json"


def list_exams() -> dict:
    return json.loads(_path().read_text(encoding="utf-8")) if _path().exists() else {}


def get_exam(exam_id: str) -> dict:
    return list_exams()[exam_id]  # KeyError if the exam is not registered


def save_exam(exam_id: str, T: str, pk_T_b64: str, centre_ids: list[int], provisioned_at: str) -> None:
    with _lock:
        exams = list_exams()
        exams[exam_id] = {"T": T, "pk_T_b64": pk_T_b64, "provisioned_at": provisioned_at, "centre_ids": centre_ids}
        _path().write_text(json.dumps(exams, indent=1), encoding="utf-8")
