"""Import / Export routes — CSV upload and case export."""

import csv
import io
import os
import tempfile
from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from sqlalchemy.orm import Session

from config.db import get_db
from config.templates import templates
from models.asset import Asset
from models.case_model import Case
from models.symptom import Symptom
from services.csv_import import import_csv

router = APIRouter(prefix="/import")


# ── Import page ────────────────────────────────────────────────────

@router.get("", response_class=HTMLResponse)
async def import_page(request: Request):
    """Show the import page with CSV upload form and instructions."""
    return templates.TemplateResponse(request, "import.html", {})


@router.post("/csv")
async def upload_csv(
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """Handle CSV file upload and import cases."""
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are accepted.")

    # Save uploaded file to a temp location for the import service
    with tempfile.NamedTemporaryFile(suffix=".csv", delete=False, mode="wb") as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name

    try:
        result = import_csv(db, tmp_path)
        db.commit()
    except Exception as e:
        db.rollback()
        result = {"total_rows": 0, "imported": 0, "updated": 0, "errors": [str(e)]}
    finally:
        # Clean up temp file
        try:
            os.unlink(tmp_path)
        except OSError:
            pass

    return templates.TemplateResponse(request, "import.html", {"result": result})


# ── Export cases as CSV ────────────────────────────────────────────

@router.get("/export/cases")
async def export_cases(
    request: Request,
    status_filter: str = Query(None),
    db: Session = Depends(get_db),
):
    """Export all cases (with symptoms) as a downloadable CSV."""
    query = db.query(Case)
    if status_filter:
        query = query.filter(Case.status == status_filter)

    cases = query.order_by(Case.case_number).all()

    output = io.StringIO()
    writer = csv.writer(output)

    # Header row
    writer.writerow([
        "case_number", "title", "description", "status", "priority",
        "reported_by", "reported_at", "resolved_at", "resolution_summary",
        "site_name", "asset_tag_name", "asset_type_code", "manufacturer",
        "symptom_text", "symptom_tag", "severity",
    ])

    for case in cases:
        # Resolve related objects
        site_name = ""
        asset_tag_name = ""
        asset_type_code = ""
        manufacturer_name = ""
        try:
            if case.asset:
                asset_tag_name = case.asset.tag_name or ""
                if case.asset.site:
                    site_name = case.asset.site.name or ""
                if case.asset.asset_type:
                    asset_type_code = case.asset.asset_type.code or ""
                if case.asset.manufacturer:
                    manufacturer_name = case.asset.manufacturer.name or ""
        except Exception:
            pass

        reported_at_str = case.reported_at.isoformat() if case.reported_at else ""
        resolved_at_str = case.resolved_at.isoformat() if case.resolved_at else ""

        symptom_rows = []
        for symptom in case.symptoms:
            symptom_rows.append([
                case.case_number,
                case.title or "",
                case.description or "",
                case.status,
                case.priority,
                case.reported_by or "",
                reported_at_str,
                resolved_at_str,
                case.resolution_summary or "",
                site_name,
                asset_tag_name,
                asset_type_code,
                manufacturer_name,
                symptom.symptom_text or "",
                symptom.symptom_tag or "",
                symptom.severity,
            ])

        # If no symptoms, still output the case row
        if not symptom_rows:
            symptom_rows.append([
                case.case_number,
                case.title or "",
                case.description or "",
                case.status,
                case.priority,
                case.reported_by or "",
                reported_at_str,
                resolved_at_str,
                case.resolution_summary or "",
                site_name,
                asset_tag_name,
                asset_type_code,
                manufacturer_name,
                "", "", "",
            ])

        for row_data in symptom_rows:
            writer.writerow(row_data)

    output.seek(0)

    filename = f"maintrec_cases_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

    return StreamingResponse(
        iter([output.getvalue().encode("utf-8")]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
