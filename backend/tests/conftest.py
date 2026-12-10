"""Test setup: every test run uses its own temporary data and keystore folders.

The environment variables are set before any app module is imported, so the real
backend/data and backend/keystore folders are never touched by tests.
"""

import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="ghostpaper-test-")
os.environ.setdefault("GHOST_DATA_DIR", os.path.join(_TMP, "data"))
os.environ.setdefault("GHOST_KEYSTORE_DIR", os.path.join(_TMP, "keystore"))
os.environ.setdefault("DEMO_MODE", "true")
os.environ.setdefault("GHOST_TIMESERVER_URL", "inprocess")

import pytest  # noqa: E402

from app.core.db import init_db  # noqa: E402

init_db()


@pytest.fixture
def clean_audit():
    """Empty the audit log so a test sees only its own entries."""
    from app.core.db import SessionLocal
    from app.core.models import AuditLog

    with SessionLocal() as db:
        db.query(AuditLog).delete()
        db.commit()
    yield
