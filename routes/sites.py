"""Site management routes — CRUD for sites."""

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from config.db import get_db
from config.templates import templates
from models.site import Site

router = APIRouter(prefix="/sites")


@router.get("", response_class=HTMLResponse)
async def list_sites(request: Request, db: Session = Depends(get_db)):
    """List all sites."""
    sites = db.query(Site).order_by(Site.name).all()
    return templates.TemplateResponse(request, "sites.html", {"sites": sites})


@router.get("/new", response_class=HTMLResponse)
async def new_site_form(request: Request):
    """Show site creation form."""
    return templates.TemplateResponse(request, "site_new.html", {})


@router.post("/new")
async def create_site(
    request: Request,
    name: str = Form(...),
    location: str = Form(None),
    db: Session = Depends(get_db),
):
    """Create a new site and redirect to the list."""
    existing = db.query(Site).filter(Site.name == name).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Site '{name}' already exists.")

    site = Site(name=name, location=location)
    db.add(site)
    db.commit()
    return RedirectResponse(url="/sites", status_code=303)


@router.get("/{site_id}", response_class=HTMLResponse)
async def site_detail(request: Request, site_id: int, db: Session = Depends(get_db)):
    """Show site detail with its assets."""
    site = db.query(Site).filter(Site.id == site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found.")
    return templates.TemplateResponse(request, "site_detail.html", {"site": site})


@router.post("/{site_id}/update")
async def update_site(
    request: Request,
    site_id: int,
    name: str = Form(...),
    location: str = Form(None),
    db: Session = Depends(get_db),
):
    """Update a site and redirect."""
    site = db.query(Site).filter(Site.id == site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found.")

    site.name = name
    site.location = location
    db.commit()
    return RedirectResponse(url="/sites", status_code=303)


@router.post("/{site_id}/delete")
async def delete_site(request: Request, site_id: int, db: Session = Depends(get_db)):
    """Delete a site (cascades to assets, cases, etc.)."""
    site = db.query(Site).filter(Site.id == site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found.")

    db.delete(site)
    db.commit()
    return RedirectResponse(url="/sites", status_code=303)
