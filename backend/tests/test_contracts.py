"""M10 contract check: every endpoint in CLAUDE.md section 9 exists, and all nine module routers load."""

import re
from pathlib import Path

from fastapi.testclient import TestClient

import timeserver.main as ts
from app.main import app

CLAUDE = Path(__file__).resolve().parents[2] / "CLAUDE.md"
ENDPOINT = re.compile(r"`(GET|POST) (/(?:api|time)/[^`\s?]+)")


def _shape(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "{}", path)


def _documented() -> list[tuple[str, str]]:
    text = CLAUDE.read_text(encoding="utf-8")
    section = text[text.index("## 9. API contracts"):text.index("## 10.")]
    return sorted(set(ENDPOINT.findall(section)))


def _routes(application) -> set[tuple[str, str]]:
    """From the OpenAPI schema, which lists every route however routers are nested."""
    return {(m.upper(), _shape(path)) for path, ops in application.openapi()["paths"].items() for m in ops}


def test_every_documented_endpoint_exists():
    documented = _documented()
    assert len(documented) > 60
    api, time = _routes(app), _routes(ts.app)
    missing = [(m, p) for m, p in documented if (m, _shape(p)) not in (time if p.startswith("/time") else api)]
    assert missing == [], missing


def test_health_lists_all_nine_modules():
    modules = TestClient(app).get("/api/health").json()["modules"]
    assert sorted(modules) == sorted(["bank", "papers", "vault", "offline", "ledger", "printing", "trace", "benchmark", "attacks"])
