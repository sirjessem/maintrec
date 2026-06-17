"""Knowledge base routes — CRUD for expert rules."""

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import or_ as sa_or
from sqlalchemy.orm import Session

from config.db import get_db
from config.templates import templates
from models.asset_type import AssetType
from models.knowledge_rule import KnowledgeRule

router = APIRouter(prefix="/knowledge")


# ── List rules ─────────────────────────────────────────────────────

@router.get("", response_class=HTMLResponse)
async def list_rules(request: Request, q: str = Query(None), db: Session = Depends(get_db)):
    """List knowledge base rules with optional search."""
    query = db.query(KnowledgeRule)

    if q:
        search_term = f"%{q}%"
        query = query.filter(
            sa_or(
                KnowledgeRule.rule_code.ilike(search_term),
                KnowledgeRule.failure_mode.ilike(search_term),
                KnowledgeRule.resolution_pattern.ilike(search_term),
            )
        )

    rules = query.order_by(KnowledgeRule.rule_code).all()

    return templates.TemplateResponse(request, "knowledge.html", {
        "rules": rules,
        "search_q": q,
    })


# ── Create rule ────────────────────────────────────────────────────

@router.get("/new", response_class=HTMLResponse)
async def new_rule_form(request: Request, db: Session = Depends(get_db)):
    """Show knowledge rule creation form."""
    asset_types = db.query(AssetType).order_by(AssetType.code).all()

    return templates.TemplateResponse(request, "knowledge_new.html", {"asset_types": asset_types})


@router.post("/new")
async def create_rule(
    request: Request,
    rule_code: str = Form(...),
    failure_mode: str = Form(""),
    asset_type_id: int | None = Form(None),
    symptom_tags_raw: str = Form(""),          # pipe-separated or comma-separated
    confidence_score: int = Form(70),
    recommended_actions_raw: str = Form(""),    # one per line or pipe-separated
    resolution_pattern: str = Form(""),
    db: Session = Depends(get_db),
):
    """Create a new knowledge rule."""
    existing = db.query(KnowledgeRule).filter(
        KnowledgeRule.rule_code == rule_code
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Rule code '{rule_code}' already exists.")

    # Parse symptom tags
    symptom_tags = [t.strip() for t in symptom_tags_raw.replace(",", "|").split("|") if t.strip()]

    # Parse recommended actions (newline or pipe separated)
    if "\n" in recommended_actions_raw:
        recommended_actions = [a.strip() for a in recommended_actions_raw.split("\n") if a.strip()]
    else:
        recommended_actions = [a.strip() for a in recommended_actions_raw.replace(",", "|").split("|") if a.strip()]

    # Clamp confidence
    confidence_score = max(0, min(100, confidence_score))

    rule = KnowledgeRule(
        rule_code=rule_code,
        failure_mode=failure_mode or None,
        asset_type_id=asset_type_id,
        symptom_tags=symptom_tags if symptom_tags else None,
        confidence_score=confidence_score,
        recommended_actions=recommended_actions if recommended_actions else None,
        resolution_pattern=resolution_pattern or None,
        is_active=True,
    )
    db.add(rule)
    db.commit()
    return RedirectResponse(url="/knowledge", status_code=303)


# ── Edit rule ──────────────────────────────────────────────────────

@router.get("/{rule_id}/edit", response_class=HTMLResponse)
async def edit_rule_form(request: Request, rule_id: int, db: Session = Depends(get_db)):
    """Show knowledge rule edit form."""
    rule = db.query(KnowledgeRule).filter(KnowledgeRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found.")

    asset_types = db.query(AssetType).order_by(AssetType.code).all()

    return templates.TemplateResponse(request, "knowledge_edit.html", {
        "rule": rule,
        "asset_types": asset_types,
    })


@router.post("/{rule_id}/update")
async def update_rule(
    request: Request,
    rule_id: int,
    failure_mode: str = Form(""),
    asset_type_id: int | None = Form(None),
    symptom_tags_raw: str = Form(""),
    confidence_score: int = Form(70),
    recommended_actions_raw: str = Form(""),
    resolution_pattern: str = Form(""),
    db: Session = Depends(get_db),
):
    """Update a knowledge rule."""
    rule = db.query(KnowledgeRule).filter(KnowledgeRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found.")

    symptom_tags = [t.strip() for t in symptom_tags_raw.replace(",", "|").split("|") if t.strip()]
    if "\n" in recommended_actions_raw:
        recommended_actions = [a.strip() for a in recommended_actions_raw.split("\n") if a.strip()]
    else:
        recommended_actions = [a.strip() for a in recommended_actions_raw.replace(",", "|").split("|") if a.strip()]

    rule.failure_mode = failure_mode or None
    rule.asset_type_id = asset_type_id
    rule.symptom_tags = symptom_tags if symptom_tags else None
    rule.confidence_score = max(0, min(100, confidence_score))
    rule.recommended_actions = recommended_actions if recommended_actions else None
    rule.resolution_pattern = resolution_pattern or None

    db.commit()
    return RedirectResponse(url="/knowledge", status_code=303)


# ── Toggle active ──────────────────────────────────────────────────

@router.post("/{rule_id}/toggle")
async def toggle_rule(request: Request, rule_id: int, db: Session = Depends(get_db)):
    """Toggle the is_active flag on a rule."""
    rule = db.query(KnowledgeRule).filter(KnowledgeRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found.")

    rule.is_active = not rule.is_active
    db.commit()
    return RedirectResponse(url="/knowledge", status_code=303)


# ── Delete rule ────────────────────────────────────────────────────

@router.post("/{rule_id}/delete")
async def delete_rule(request: Request, rule_id: int, db: Session = Depends(get_db)):
    """Delete a knowledge rule."""
    rule = db.query(KnowledgeRule).filter(KnowledgeRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found.")

    db.delete(rule)
    db.commit()
    return RedirectResponse(url="/knowledge", status_code=303)
