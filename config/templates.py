"""Shared Jinja2 templates instance — used by all route modules and main.py."""

from fastapi.templating import Jinja2Templates
from pathlib import Path

_TEMPLATE_DIR = str(Path(__file__).resolve().parent.parent / "templates")

# Singleton — exactly ONE Jinja2Templates instance for the entire app
templates = Jinja2Templates(directory=_TEMPLATE_DIR)
