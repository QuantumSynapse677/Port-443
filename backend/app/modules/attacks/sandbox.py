"""Sandbox copies of the demo state, so attacks never touch the live data."""

import os
import shutil
import sqlite3
import tempfile
from pathlib import Path

from app.core import config

DATA_FILES = ("forensic_index.bin", "exams.json", "generation_report.json", "ledger_root.json", "bank_meta.json")


def _link_or_copy(src: str, dst: str) -> None:
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def db_path() -> Path:
    if not config.DB_URL.startswith("sqlite:///"):
        raise RuntimeError("The attack sandbox needs the SQLite database.")
    return Path(config.DB_URL[len("sqlite:///"):])


def create_sandbox() -> Path:
    """A temporary folder with data/ (database via the sqlite3 backup API, plus small public files) and keystore/."""
    root = Path(tempfile.mkdtemp(prefix="ghost-attack-"))
    (root / "data").mkdir()
    src, dst = sqlite3.connect(db_path()), sqlite3.connect(root / "data" / "ghost.db")
    try:
        src.backup(dst)  # safe while the API is running
    finally:
        src.close()
        dst.close()
    for name in DATA_FILES:
        if (config.DATA_DIR / name).exists():
            shutil.copy2(config.DATA_DIR / name, root / "data" / name)
    if config.KEYSTORE_DIR.exists():
        # Hard links make the copy instant. Safe because keystore.save() always writes a temp file and os.replace()s it,
        # so a write in the sandbox gets a new file and never changes the live one (test_attacks checks the hashes).
        shutil.copytree(config.KEYSTORE_DIR, root / "keystore", copy_function=_link_or_copy)
    else:
        (root / "keystore").mkdir()
    return root


def destroy_sandbox(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)
