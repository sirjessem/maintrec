"""Dashboard routes — stats API endpoint and dashboard page."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from config.db import get_db
from config.templates import templates
from services.report_generator import generate_dashboard_stats

router = APIRouter()


@router.get("/api/stats")
async def dashboard_stats(db: Session = Depends(get_db)):
    """Return JSON dashboard statistics."""
    return generate_dashboard_stats(db)
