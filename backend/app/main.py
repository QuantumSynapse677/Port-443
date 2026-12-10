"""Ghost Paper API: creates the app, loads every module router, handles SecurityViolation.

Module routers: each module exposes `router` (a FastAPI APIRouter) in
app/modules/<name>/router.py. They are loaded if present, so the app starts even
when a teammate's module is not merged yet. Check GET /api/health to see which loaded.
"""

import importlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core import audit, config
from app.core.db import init_db
from app.core.errors import SecurityViolation
from app.core.schemas import AuditEntry, AuditVerifyResponse, HealthResponse

log = logging.getLogger("ghostpaper")


def _include_module_routers(app: FastAPI) -> list[str]:
    loaded: list[str] = []
    for name in config.MODULE_NAMES:
        target = f"app.modules.{name}.router"
        try:
            module = importlib.import_module(target)
        except ModuleNotFoundError as exc:
            if exc.name == target:
                continue  # module not built yet: fine
            log.warning("Module %s not loaded, missing dependency: %s", name, exc)
            continue
        router = getattr(module, "router", None)
        if router is None:
            log.warning("Module %s has router.py but no `router` object", name)
            continue
        app.include_router(router)
        loaded.append(name)
    return loaded


async def _security_violation_handler(request: Request, exc: SecurityViolation) -> JSONResponse:
    audit.record_violation("api", f"{request.method} {request.url.path}", exc)
    return JSONResponse(status_code=403, content=exc.to_response())


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        init_db()
        yield

    app = FastAPI(title="Ghost Paper API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware, allow_origins=config.FRONTEND_ORIGINS,
        allow_methods=["*"], allow_headers=["*"],
    )
    app.add_exception_handler(SecurityViolation, _security_violation_handler)
    init_db()  # also here, so TestClient without lifespan works
    loaded = _include_module_routers(app)
    app.state.loaded_modules = loaded

    @app.get("/api/health", response_model=HealthResponse, tags=["core"])
    def health() -> HealthResponse:
        return HealthResponse(ok=True, modules=loaded)

    @app.get("/api/audit", response_model=list[AuditEntry], tags=["core"])
    def audit_recent(limit: int = Query(50, ge=1, le=500)) -> list[dict]:
        return audit.recent(limit)

    @app.get("/api/audit/verify", response_model=AuditVerifyResponse, tags=["core"])
    def audit_verify() -> dict:
        return audit.chain_status()

    return app


app = create_app()
