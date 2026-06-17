"""Asset management routes — CRUD for assets."""

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from config.db import get_db
from config.templates import templates
from models.asset import Asset
from models.asset_type import AssetType
from models.manufacturer import Manufacturer
from models.site import Site

router = APIRouter(prefix="/assets")


@router.get("", response_class=HTMLResponse)
async def list_assets(
    request: Request,
    site_id: int | None = Query(None),
    asset_type_id: int | None = Query(None),
    status_filter: str | None = Query(None),
    db: Session = Depends(get_db),
):
    """List assets with optional filters."""
    query = db.query(Asset)

    if site_id:
        query = query.filter(Asset.site_id == site_id)
    if asset_type_id:
        query = query.filter(Asset.asset_type_id == asset_type_id)
    if status_filter:
        query = query.filter(Asset.status == status_filter)

    assets = query.order_by(Asset.tag_name).all()

    return templates.TemplateResponse(request, "assets.html", {
        "assets": assets,
        "filters": {
            "site_id": site_id,
            "asset_type_id": asset_type_id,
            "status_filter": status_filter,
        },
    })


@router.get("/new", response_class=HTMLResponse)
async def new_asset_form(request: Request, db: Session = Depends(get_db)):
    """Show asset creation form with dropdowns for site, type, manufacturer."""
    sites = db.query(Site).order_by(Site.name).all()
    manufacturers = db.query(Manufacturer).order_by(Manufacturer.name).all()
    asset_types = db.query(AssetType).order_by(AssetType.code).all()

    return templates.TemplateResponse(request, "asset_new.html", {
        "sites": sites,
        "manufacturers": manufacturers,
        "asset_types": asset_types,
    })


@router.post("/new")
async def create_asset(
    request: Request,
    site_id: int = Form(...),
    asset_type_id: int = Form(...),
    manufacturer_id: int | None = Form(None),
    serial_number: str = Form(None),
    tag_name: str = Form(...),
    db: Session = Depends(get_db),
):
    """Create a new asset and redirect to list."""
    site = db.query(Site).filter(Site.id == site_id).first()
    if not site:
        raise HTTPException(status_code=400, detail="Invalid site.")

    asset_type = db.query(AssetType).filter(AssetType.id == asset_type_id).first()
    if not asset_type:
        raise HTTPException(status_code=400, detail="Invalid asset type.")

    manufacturer = None
    if manufacturer_id:
        manufacturer = db.query(Manufacturer).filter(
            Manufacturer.id == manufacturer_id
        ).first()
        if not manufacturer:
            raise HTTPException(status_code=400, detail="Invalid manufacturer.")

    asset = Asset(
        site_id=site_id,
        asset_type_id=asset_type_id,
        manufacturer_id=manufacturer_id,
        serial_number=serial_number or None,
        tag_name=tag_name,
    )
    db.add(asset)
    db.commit()
    return RedirectResponse(url="/assets", status_code=303)


@router.get("/{asset_id}", response_class=HTMLResponse)
async def asset_detail(request: Request, asset_id: int, db: Session = Depends(get_db)):
    """Show asset detail with its cases."""
    asset = db.query(Asset).filter(Asset.id == asset_id).first()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found.")

    return templates.TemplateResponse(request, "asset_detail.html", {"asset": asset})


@router.post("/{asset_id}/update")
async def update_asset(
    request: Request,
    asset_id: int,
    site_id: int = Form(...),
    asset_type_id: int = Form(...),
    manufacturer_id: int | None = Form(None),
    serial_number: str = Form(None),
    tag_name: str = Form(...),
    status: str = Form("active"),
    db: Session = Depends(get_db),
):
    """Update an asset and redirect."""
    asset = db.query(Asset).filter(Asset.id == asset_id).first()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found.")

    asset.site_id = site_id
    asset.asset_type_id = asset_type_id
    asset.manufacturer_id = manufacturer_id
    asset.serial_number = serial_number or None
    asset.tag_name = tag_name
    asset.status = status if status in ("active", "decommissioned", "under_repair") else "active"

    db.commit()
    return RedirectResponse(url="/assets", status_code=303)


@router.post("/{asset_id}/delete")
async def delete_asset(request: Request, asset_id: int, db: Session = Depends(get_db)):
    """Delete an asset (cascades to cases)."""
    asset = db.query(Asset).filter(Asset.id == asset_id).first()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found.")

    db.delete(asset)
    db.commit()
    return RedirectResponse(url="/assets", status_code=303)
