"""CSV import service — parse and import cases from CSV files."""

import csv
from datetime import datetime

from sqlalchemy import select

from models.asset import Asset
from models.asset_type import AssetType
from models.case_model import Case, generate_case_number
from models.manufacturer import Manufacturer
from models.resolution import Resolution
from models.site import Site
from models.symptom import Symptom


# Mapping of accepted CSV header names to normalized field names
_HEADER_MAP = {
    "site_name": "site_name",
    "asset_type_code": "asset_type_code",
    "manufacturer": "manufacturer",
    "serial_number": "serial_number",
    "tag_name": "tag_name",
    "case_title": "title",
    "case_description": "description",
    "symptoms": "symptoms",  # pipe-separated symptom text
    "symptom_tags": "symptom_tags",  # pipe-separated tags e.g. "vibration_high|overheating"
    "severity": "severity",
    "priority": "priority",
    "status": "status",
    "reported_by": "reported_by",
    "reported_date": "reported_at",
    "resolution_text": "resolution_text",
    "action_taken": "action_taken",
    "parts_used": "parts_used",
}


def parse_csv(file_path: str) -> list[dict]:
    """Read a CSV file and return a list of normalized row dicts.

    Uses flexible header mapping so column names can vary slightly.
    Returns one dict per data row with standardized keys.
    """
    rows: list[dict] = []

    with open(file_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            return rows

        # Build a lowercase header map for the actual file
        col_map = {}
        for raw_header in reader.fieldnames:
            normalized = raw_header.strip().lower()
            if normalized in _HEADER_MAP:
                col_map[raw_header] = _HEADER_MAP[normalized]

        for row_num, row in enumerate(reader, start=2):  # header is row 1
            mapped: dict = {}
            for orig_key, value in row.items():
                target_key = col_map.get(orig_key)
                if target_key:
                    mapped[target_key] = (value or "").strip()
            mapped["_row"] = row_num
            rows.append(mapped)

    return rows


def import_csv(session, file_path: str) -> dict:
    """Import cases from a CSV file into the database.

    For each row: ensures Site, AssetType, Manufacturer, and Asset exist, then
    creates or updates a Case with Symptoms and Resolutions.

    Returns summary: {total_rows, imported, updated, errors}
    """
    rows = parse_csv(file_path)
    result = {"total_rows": len(rows), "imported": 0, "updated": 0, "errors": []}

    for row in rows:
        row_num = row.get("_row", "?")
        try:
            _import_row(session, row)
            # Determine if imported (new) or updated based on whether case_number existed
            # We track this inside _import_row by appending to a mutable holder
            if row.get("_imported"):
                result["imported"] += 1
            elif row.get("_updated"):
                result["updated"] += 1
        except Exception as exc:
            result["errors"].append(f"Row {row_num}: {exc}")

    return result


def _import_row(session, row: dict) -> None:
    """Process a single CSV row into database records."""

    # --- Ensure Site ---
    site_name = row.get("site_name", "").strip()
    if not site_name:
        raise ValueError("Missing site_name")

    site = session.execute(select(Site).where(Site.name == site_name)).scalar_one_or_none()
    if not site:
        site = Site(name=site_name)
        session.add(site)
        session.flush()

    # --- Ensure Manufacturer ---
    manufacturer_name = row.get("manufacturer", "").strip()
    if manufacturer_name:
        manufacturer = session.execute(
            select(Manufacturer).where(Manufacturer.name == manufacturer_name)
        ).scalar_one_or_none()
        if not manufacturer:
            manufacturer = Manufacturer(name=manufacturer_name)
            session.add(manufacturer)
            session.flush()
        manufacturer_id = manufacturer.id
    else:
        manufacturer_id = None

    # --- Ensure AssetType ---
    asset_type_code = row.get("asset_type_code", "").strip()
    if not asset_type_code:
        raise ValueError("Missing asset_type_code")

    asset_type = session.execute(
        select(AssetType).where(AssetType.code == asset_type_code)
    ).scalar_one_or_none()
    if not asset_type:
        asset_type = AssetType(code=asset_type_code, display_name=asset_type_code, manufacturer_id=manufacturer_id)
        session.add(asset_type)
        session.flush()

    # --- Ensure Asset ---
    tag_name = row.get("tag_name", "").strip()
    if not tag_name:
        raise ValueError("Missing tag_name")

    asset = session.execute(
        select(Asset).where(Asset.tag_name == tag_name, Asset.site_id == site.id)
    ).scalar_one_or_none()
    if not asset:
        asset = Asset(
            site_id=site.id,
            asset_type_id=asset_type.id,
            manufacturer_id=manufacturer_id,
            serial_number=row.get("serial_number", "").strip() or None,
            tag_name=tag_name,
        )
        session.add(asset)
        session.flush()

    # --- Find or create Case by tag_name + title combo (approximate dedup) ---
    title = row.get("title", "Imported case")
    description = row.get("description", "")
    status = row.get("status", "open").strip()
    priority = row.get("priority", "medium").strip()
    reported_by = row.get("reported_by", "").strip() or None
    reported_date_str = row.get("reported_at", "").strip()

    # Try to find existing case by asset + title (for update detection)
    existing_case = session.execute(
        select(Case).where(
            Case.asset_id == asset.id,
            Case.title == title,
            Case.status.in_(["resolved", "closed"]),
        )
    ).scalar_one_or_none()

    if existing_case:
        # Update existing case fields from CSV
        row["_updated"] = True
        if description:
            existing_case.description = description
        if status and status != existing_case.status:
            existing_case.status = status
        if priority and priority != existing_case.priority:
            existing_case.priority = priority

        # Update resolution summary if provided
        resolution_text = row.get("resolution_text", "").strip()
        action_taken = row.get("action_taken", "").strip()
        parts_used = row.get("parts_used", "").strip()

        if resolution_text or action_taken:
            existing_case.resolution_summary = resolution_text or ""

        # Add new symptom entries if provided (check for dupes)
        symptoms_raw = row.get("symptoms", "")
        tags_raw = row.get("symptom_tags", "")
        severity = row.get("severity", "moderate")

        if symptoms_raw or tags_raw:
            _add_symptoms(session, existing_case.id, symptoms_raw, tags_raw, severity)

        # Add resolution record
        if resolution_text:
            existing_resolutions = [r for r in existing_case.resolutions]
            already_exists = any(r.resolution_text == resolution_text for r in existing_resolutions)
            if not already_exists:
                res = Resolution(
                    case_id=existing_case.id,
                    resolution_text=resolution_text,
                    action_taken=action_taken or None,
                    parts_used=parts_used or None,
                )
                session.add(res)

        session.flush()
    else:
        # Create new case
        row["_imported"] = True

        reported_at = None
        if reported_date_str:
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%m/%d/%Y"):
                try:
                    reported_at = datetime.strptime(reported_date_str, fmt)
                    break
                except ValueError:
                    continue

        case = Case(
            case_number=generate_case_number(session),
            asset_id=asset.id,
            title=title,
            description=description or None,
            status=status if status in ("open", "in_progress", "resolved", "closed") else "open",
            priority=priority if priority in ("low", "medium", "high", "critical") else "medium",
            reported_by=reported_by,
            reported_at=reported_at,
        )
        session.add(case)
        session.flush()

        # Add symptoms
        symptoms_raw = row.get("symptoms", "")
        tags_raw = row.get("symptom_tags", "")
        severity_val = row.get("severity", "moderate").strip() or "moderate"

        _add_symptoms(session, case.id, symptoms_raw, tags_raw, severity_val)

        # Add resolution
        resolution_text = row.get("resolution_text", "").strip()
        action_taken = row.get("action_taken", "").strip()
        parts_used = row.get("parts_used", "").strip()

        if resolution_text:
            res = Resolution(
                case_id=case.id,
                resolution_text=resolution_text,
                action_taken=action_taken or None,
                parts_used=parts_used or None,
            )
            session.add(res)

            # Set case-level fields
            case.resolution_summary = resolution_text
            if status in ("resolved", "closed"):
                from datetime import timezone
                now = datetime.now(timezone.utc)
                case.resolved_at = now


def _add_symptoms(
    session,
    case_id: int,
    symptoms_raw: str,
    tags_raw: str,
    severity: str,
) -> None:
    """Create Symptom records from pipe-separated symptom text and tags."""
    symptom_texts = [s.strip() for s in symptoms_raw.split("|") if s.strip()]
    tag_list = [t.strip() for t in tags_raw.split("|") if t.strip()]

    for i, text in enumerate(symptom_texts):
        tag = tag_list[i] if i < len(tag_list) else None
        symptom = Symptom(
            case_id=case_id,
            symptom_text=text,
            symptom_tag=tag,
            severity=severity if severity in ("minor", "moderate", "severe") else "moderate",
        )
        session.add(symptom)

    # Handle tags that outnumber text entries
    for tag in tag_list[len(symptom_texts):]:
        symptom = Symptom(
            case_id=case_id,
            symptom_text=tag,
            symptom_tag=tag,
            severity=severity if severity in ("minor", "moderate", "severe") else "moderate",
        )
        session.add(symptom)
