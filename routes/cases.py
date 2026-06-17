"""Case management routes — the core module for maintenance tracking."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from config.db import get_db
from config.templates import templates
from models.asset import Asset
from models.asset_type import AssetType
from models.case_model import Case, generate_case_number
from models.resolution import Resolution
from models.site import Site
from models.symptom import Symptom
from services.pattern_matching import analyze_case
from services.report_generator import generate_report_text

router = APIRouter(prefix="/cases")


# ── List cases ─────────────────────────────────────────────────────

@router.get("", response_class=HTMLResponse)
async def list_cases(
    request: Request,
    q: str = Query(None),
    site_id: int | None = Query(None),
    status_filter: str | None = Query(None),
    priority_filter: str | None = Query(None),
    asset_type_id: int | None = Query(None),
    sort_by: str = Query("reported_at"),
    sort_dir: str = Query("desc"),
    db: Session = Depends(get_db),
):
    """List cases with optional search, filters, and dynamic sorting."""
    from sqlalchemy import case as sql_case
    from models.site import Site as ModelSite
    from models.asset_type import AssetType as ModelAssetType

    query = db.query(Case)

    if q:
        search_term = f"%{q}%"
        query = query.filter(
            Case.title.ilike(search_term)
            | Case.case_number.ilike(search_term)
            | Case.description.ilike(search_term)
        )

    if site_id:
        site_asset_ids = db.query(Asset.id).filter(Asset.site_id == site_id).subquery()
        query = query.filter(Case.asset_id.in_(site_asset_ids))

    if status_filter:
        query = query.filter(Case.status == status_filter)

    if priority_filter:
        query = query.filter(Case.priority == priority_filter)

    if asset_type_id:
        type_asset_ids = db.query(Asset.id).filter(
            Asset.asset_type_id == asset_type_id
        ).subquery()
        query = query.filter(Case.asset_id.in_(type_asset_ids))

    # Apply sorting
    if sort_by == "site":
        query = query.join(Asset, Case.asset_id == Asset.id).join(ModelSite, Asset.site_id == ModelSite.id)
        query = query.order_by(ModelSite.name.asc() if sort_dir == "asc" else ModelSite.name.desc())
    elif sort_by == "equipment_type":
        query = query.join(Asset, Case.asset_id == Asset.id).join(ModelAssetType, Asset.asset_type_id == ModelAssetType.id)
        query = query.order_by(ModelAssetType.display_name.asc() if sort_dir == "asc" else ModelAssetType.display_name.desc())
    elif sort_by == "priority":
        priority_order = sql_case(
            (Case.priority == "critical", 1),
            (Case.priority == "high", 2),
            (Case.priority == "medium", 3),
            (Case.priority == "low", 4),
            else_=5
        )
        query = query.order_by(priority_order.asc() if sort_dir == "asc" else priority_order.desc())
    elif sort_by == "case_number":
        query = query.order_by(Case.case_number.asc() if sort_dir == "asc" else Case.case_number.desc())
    elif sort_by == "title":
        query = query.order_by(Case.title.asc() if sort_dir == "asc" else Case.title.desc())
    elif sort_by == "status":
        query = query.order_by(Case.status.asc() if sort_dir == "asc" else Case.status.desc())
    else:  # default: reported_at
        query = query.order_by(Case.reported_at.asc() if sort_dir == "asc" else Case.reported_at.desc())

    cases = query.all()

    # Query dropdown options for UI filters
    filter_sites = db.query(ModelSite).order_by(ModelSite.name).all()
    filter_asset_types = db.query(ModelAssetType).order_by(ModelAssetType.display_name).all()

    return templates.TemplateResponse(request, "cases.html", {
        "cases": cases,
        "filter_sites": filter_sites,
        "filter_asset_types": filter_asset_types,
        "filters": {
            "q": q,
            "site_id": site_id,
            "status_filter": status_filter,
            "priority_filter": priority_filter,
            "asset_type_id": asset_type_id,
            "sort_by": sort_by,
            "sort_dir": sort_dir,
        },
    })


# ── New case ───────────────────────────────────────────────────────

@router.get("/new", response_class=HTMLResponse)
async def new_case_form(request: Request, db: Session = Depends(get_db)):
    """Show new case form with asset selector."""
    assets = db.query(Asset).order_by(Asset.tag_name).all()
    sites = db.query(Site).order_by(Site.name).all()

    return templates.TemplateResponse(request, "case_new.html", {
        "assets": assets,
        "sites": sites,
    })


@router.post("/new")
async def create_case(
    request: Request,
    asset_id: int = Form(...),
    title: str = Form(...),
    description: str = Form(None),
    priority: str = Form("medium"),
    reported_by: str = Form(None),
    symptoms_text: str = Form(""),      # free-form symptom text (pipe-separated)
    symptoms_tags: str = Form(""),      # pipe-separated tags
    symptom_severity: str = Form("moderate"),
    db: Session = Depends(get_db),
):
    """Create a new case with symptoms, run pattern matching analysis."""
    asset = db.query(Asset).filter(Asset.id == asset_id).first()
    if not asset:
        raise HTTPException(status_code=400, detail="Invalid asset.")

    # Fetch dropdown data before creating case
    all_assets = db.query(Asset).order_by(Asset.tag_name).all()
    all_sites = db.query(Site).order_by(Site.name).all()

    case_number = generate_case_number(db)

    case = Case(
        case_number=case_number,
        asset_id=asset_id,
        title=title,
        description=description or None,
        priority=priority if priority in ("low", "medium", "high", "critical") else "medium",
        reported_by=reported_by or None,
    )
    db.add(case)
    db.flush()

    # Parse and add symptoms
    symptom_texts = [s.strip() for s in symptoms_text.split("|") if s.strip()]
    tag_list = [t.strip() for t in symptoms_tags.split("|") if t.strip()]

    for i, text in enumerate(symptom_texts):
        tag = tag_list[i] if i < len(tag_list) else None
        db.add(Symptom(
            case_id=case.id,
            symptom_text=text,
            symptom_tag=tag,
            severity=symptom_severity if symptom_severity in ("minor", "moderate", "severe") else "moderate",
        ))

    # Extra tags without text entries
    for tag in tag_list[len(symptom_texts):]:
        db.add(Symptom(
            case_id=case.id,
            symptom_text=tag,
            symptom_tag=tag,
            severity=symptom_severity if symptom_severity in ("minor", "moderate", "severe") else "moderate",
        ))

    db.commit()

    # Run pattern matching analysis (session still open)
    analysis = analyze_case(db, case.id)

    return templates.TemplateResponse(request, "case_new.html", {
        "assets": all_assets,
        "sites": all_sites,
        "created_case": case,
        "analysis": analysis,
        "message": f"Case {case_number} created successfully.",
    })


# ── Case detail ────────────────────────────────────────────────────

@router.get("/{case_id}", response_class=HTMLResponse)
async def case_detail(request: Request, case_id: int, db: Session = Depends(get_db)):
    """Show full case detail with symptoms, resolutions, and pattern match results."""
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")

    analysis = analyze_case(db, case.id)

    return templates.TemplateResponse(request, "case_detail.html", {
        "case": case,
        "analysis": analysis,
    })


# ── Update case status/resolution ──────────────────────────────────

@router.post("/{case_id}/update")
async def update_case(
    request: Request,
    case_id: int,
    status: str = Form("open"),
    priority: str = Form("medium"),
    resolution_summary: str = Form(""),
    db: Session = Depends(get_db),
):
    """Update case status and/or resolution summary."""
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")

    valid_statuses = ("open", "in_progress", "resolved", "closed")
    if status in valid_statuses and status != case.status:
        case.status = status
        if status in ("resolved", "closed"):
            case.resolved_at = datetime.now(timezone.utc)

    valid_priorities = ("low", "medium", "high", "critical")
    if priority in valid_priorities:
        case.priority = priority

    case.resolution_summary = resolution_summary or None
    db.commit()
    return RedirectResponse(url=f"/cases/{case_id}", status_code=303)


# ── Add symptom to existing case ───────────────────────────────────

@router.post("/{case_id}/add-symptom")
async def add_symptom(
    request: Request,
    case_id: int,
    symptom_text: str = Form(...),
    symptom_tag: str = Form(""),
    severity: str = Form("moderate"),
    db: Session = Depends(get_db),
):
    """Add a symptom to an existing case."""
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")

    db.add(Symptom(
        case_id=case_id,
        symptom_text=symptom_text,
        symptom_tag=symptom_tag or None,
        severity=severity if severity in ("minor", "moderate", "severe") else "moderate",
    ))
    db.commit()
    return RedirectResponse(url=f"/cases/{case_id}", status_code=303)


# ── Add resolution to case ─────────────────────────────────────────

@router.post("/{case_id}/add-resolution")
async def add_resolution(
    request: Request,
    case_id: int,
    resolution_text: str = Form(...),
    action_taken: str = Form(""),
    parts_used: str = Form(""),
    technician_name: str = Form(""),
    db: Session = Depends(get_db),
):
    """Add a resolution entry to a case."""
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")

    now = datetime.now(timezone.utc)
    resolution = Resolution(
        case_id=case_id,
        resolution_text=resolution_text,
        action_taken=action_taken or None,
        parts_used=parts_used or None,
        technician_name=technician_name or None,
        resolved_at=now,
    )
    db.add(resolution)
    case.resolution_summary = resolution_text

    # Auto-set status if not already resolved
    if case.status in ("open", "in_progress"):
        case.status = "resolved"
        case.resolved_at = now

    db.commit()
    return RedirectResponse(url=f"/cases/{case_id}", status_code=303)


# ── Case report ────────────────────────────────────────────────────

@router.get("/{case_id}/report", response_class=HTMLResponse)
async def case_report(request: Request, case_id: int, db: Session = Depends(get_db)):
    """Serve a troubleshooting report for the case as HTML or downloadable .txt."""
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")

    report_text = generate_report_text(case_id, db)

    return templates.TemplateResponse(request, "case_report.html", {
        "case": case,
        "report_text": report_text,
    })


# ── Case analysis JSON endpoint ────────────────────────────────────

@router.get("/{case_id}/analysis.json")
async def case_analysis(case_id: int, db: Session = Depends(get_db)):
    """Return JSON pattern-matching analysis for a case."""
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")

    return analyze_case(db, case.id)
