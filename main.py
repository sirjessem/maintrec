"""MaintRec — FastAPI application entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from config.db import init_db
from config.settings import settings

# Resolve absolute paths for static and templates
_PROJECT_ROOT = settings.PROJECT_ROOT


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown lifecycle."""
    init_db()
    yield


app = FastAPI(title="MaintRec", lifespan=lifespan)

# Mount static files
app.mount("/static", StaticFiles(directory=f"{_PROJECT_ROOT}/static"), name="static")

# Jinja2 templates
from config.templates import templates

# Export for use by routes that need the shared templates instance
__all__ = ["app", "templates"]

# ── Include routers (order matters: specific routes before mounts) ──
from routes.dashboard import router as dashboard_router  # noqa: E402
from routes.sites import router as sites_router  # noqa: E402
from routes.assets import router as assets_router  # noqa: E402
from routes.cases import router as cases_router  # noqa: E402
from routes.knowledge import router as knowledge_router  # noqa: E402
from routes.import_export import router as import_router  # noqa: E402
from routes.telemetry import router as telemetry_router  # noqa: E402

app.include_router(dashboard_router)
app.include_router(sites_router)
app.include_router(assets_router)
app.include_router(cases_router)
app.include_router(knowledge_router)
app.include_router(import_router)
app.include_router(telemetry_router)


# ── Default route → redirect to knowledge base ───────────────────────────

@app.get("/", response_class=RedirectResponse)
async def home(request: Request):
    """Entry point — redirects to Knowledge Base."""
    return RedirectResponse(url="/knowledge", status_code=303)


# ── Dashboard route ────────────────────────────────────────────────

@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    """Dashboard page."""
    from config.db import SessionLocal  # noqa: F811
    from services.report_generator import generate_dashboard_stats

    db = SessionLocal()
    try:
        stats = generate_dashboard_stats(db)
    finally:
        db.close()

    return templates.TemplateResponse(request, "dashboard.html", {"stats": stats})
