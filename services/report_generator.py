"""Report generator – produce troubleshooting reports and dashboard statistics."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from models.asset_type import AssetType
from models.case_model import Case
from models.knowledge_rule import KnowledgeRule
from models.site import Site
from models.symptom import Symptom
from services.pattern_matching import analyze_case


def generate_report_text(case_id: int, session) -> str:
    """Generate a formatted plain-text troubleshooting report for a case.

    Includes symptoms, historical similar cases, knowledge base matches, and
    the overall recommendation from the pattern matching engine.
    """
    case = session.get(Case, case_id)
    if not case:
        return "MAINTREC TROUBLESHOOTING REPORT\n\nCase not found."

    # Run analysis
    analysis = analyze_case(session, case_id)

    # Gather asset and site info
    asset_tag_name = None
    asset_type_display = None
    site_name = None
    try:
        if case.asset:
            asset_tag_name = case.asset.tag_name
            site_name = case.asset.site.name if case.asset.site else None
            if case.asset.asset_type:
                asset_type_display = (
                    case.asset.asset_type.display_name or case.asset.asset_type.code
                )
    except Exception:
        pass

    # Reported at formatted
    reported_at_str = ""
    if case.reported_at:
        reported_at_str = case.reported_at.strftime("%Y-%m-%d %H:%M")

    lines: list[str] = []

    # Header
    lines.append("=" * 60)
    lines.append("MAINTREC TROUBLESHOOTING REPORT")
    lines.append("=" * 60)
    lines.append(f"Case: {case.case_number} | {case.title or 'N/A'}")
    lines.append(f"Asset: {asset_tag_name or 'N/A'} ({asset_type_display or 'N/A'}) @ {site_name or 'N/A'}")
    lines.append(f"Reported: {reported_at_str} by {case.reported_by or 'N/A'}")
    lines.append(f"Status: {case.status} | Priority: {case.priority}")
    lines.append("")

    # Description
    lines.append("--- DESCRIPTION ---")
    lines.append(case.description or "No description provided.")
    lines.append("")

    # Symptoms
    lines.append("--- SYMPTOMS ---")
    if case.symptoms:
        for s in case.symptoms:
            tag_str = f" ({s.symptom_tag})" if s.symptom_tag else ""
            text_str = s.symptom_text or s.symptom_tag or "N/A"
            lines.append(f"[{s.severity}] {text_str}{tag_str}")
    else:
        lines.append("No symptoms recorded.")
    lines.append("")

    # Historical similar cases
    lines.append("--- HISTORICAL SIMILAR CASES ---")
    if analysis["similar_cases"]:
        for sc in analysis["similar_cases"]:
            res_summary = sc.get("resolution_summary") or "See case for details"
            lines.append(
                f"[{sc['similarity_pct']}% match] {sc['case_number']}: "
                f"{sc['title'] or 'N/A'} -> {res_summary}"
            )
    else:
        lines.append("No similar historical cases found.")
    lines.append("")

    # Knowledge base matches
    lines.append("--- KNOWLEDGE BASE MATCHES ---")
    if analysis["matched_rules"]:
        for rule in analysis["matched_rules"]:
            lines.append(
                f"[{rule['relevance_pct']}%] [{rule['confidence_score']}% conf] "
                f"{rule['failure_mode'] or 'N/A'}"
            )
            actions = rule.get("recommended_actions") or []
            if actions:
                for action in actions:
                    lines.append(f"  Recommended: {action}")
            if rule.get("resolution_pattern"):
                lines.append(f"  Pattern: {rule['resolution_pattern']}")
            lines.append("")
    else:
        lines.append("No knowledge base matches found.")

    # Recommended action
    lines.append("--- RECOMMENDED ACTION ---")
    lines.append(analysis.get("overall_recommendation", "Manual investigation recommended."))
    lines.append("")
    lines.append("=" * 60)

    return "\n".join(lines)


def generate_dashboard_stats(session) -> dict:
    """Generate summary statistics for the dashboard.

    Returns dict with case counts, breakdowns by priority/asset_type/site,
    average resolution time, recent cases, and top failure modes.
    """
    # Total / open / resolved counts
    total_cases = session.execute(select(func.count(Case.id))).scalar_one()

    open_cases = session.execute(
        select(func.count(Case.id)).where(Case.status.in_(["open", "in_progress"]))
    ).scalar_one()

    resolved_cases = session.execute(
        select(func.count(Case.id)).where(Case.status.in_(["resolved", "closed"]))
    ).scalar_one()

    # By priority
    priority_rows = session.execute(
        select(Case.priority, func.count(Case.id))
        .group_by(Case.priority)
    ).all()
    by_priority = {row[0]: row[1] for row in priority_rows}

    # By asset type (via joins)
    type_rows = session.execute(
        select(AssetType.code, func.count(Case.id))
        .join_from(Case, Case.asset)
        .join(AssetType)
        .group_by(AssetType.code)
    ).all()
    by_asset_type = {row[0]: row[1] for row in type_rows}

    # By site
    site_rows = session.execute(
        select(Site.name, func.count(Case.id))
        .join_from(Case, Case.asset)
        .join(Site)
        .group_by(Site.name)
    ).all()
    by_site = {row[0]: row[1] for row in site_rows}

    # Average resolution hours (resolved cases only)
    resolved_cases_full = session.execute(
        select(Case).where(
            Case.status.in_(["resolved", "closed"]),
            Case.reported_at.isnot(None),
            Case.resolved_at.isnot(None),
        )
    ).scalars().all()

    total_hours = 0.0
    count_resolved_with_times = 0
    for c in resolved_cases_full:
        reported = c.reported_at
        resolved = c.resolved_at
        if reported and resolved:
            # Normalize to timezone-aware if needed
            if reported.tzinfo is None:
                reported = reported.replace(tzinfo=timezone.utc)
            if resolved.tzinfo is None:
                resolved = resolved.replace(tzinfo=timezone.utc)
            delta = (resolved - reported).total_seconds() / 3600
            total_hours += delta
            count_resolved_with_times += 1

    avg_resolution_hours = round(total_hours / count_resolved_with_times, 1) if count_resolved_with_times else 0.0

    # Recent cases (last 10 by reported_at desc)
    recent = session.execute(
        select(Case).order_by(Case.reported_at.desc()).limit(10)
    ).scalars().all()

    recent_cases: list[dict] = []
    for c in recent:
        asset_info = f"N/A"
        site_info = "N/A"
        try:
            if c.asset:
                asset_info = c.asset.tag_name or f"Asset #{c.asset.id}"
                if c.asset.site:
                    site_info = c.asset.site.name
        except Exception:
            pass

        recent_cases.append({
            "id": c.id,
            "case_number": c.case_number,
            "title": c.title or "",
            "status": c.status,
            "priority": c.priority,
            "asset_tag": asset_info,
            "site_name": site_info,
            "reported_at": c.reported_at.strftime("%Y-%m-%d") if c.reported_at else "",
        })

    # Top failure modes (from knowledge rules matched by symptom tags that appear in cases)
    # Get all distinct symptom tags from cases
    all_tags = session.execute(
        select(Symptom.symptom_tag).where(
            Symptom.symptom_tag.isnot(None)
        ).distinct()
    ).scalars().all()

    top_failure_modes: list[dict] = []
    if all_tags:
        # Query knowledge rules that match any of these tags
        active_rules = session.execute(
            select(KnowledgeRule).where(
                KnowledgeRule.is_active == True,  # noqa: E712
                KnowledgeRule.failure_mode.isnot(None),
            )
        ).scalars().all()

        failure_counts: dict[str, int] = {}
        tag_set = set(all_tags)
        for rule in active_rules:
            if not rule.symptom_tags:
                continue
            overlap = len(tag_set & set(rule.symptom_tags))
            if overlap > 0:
                mode = rule.failure_mode or "Unknown"
                failure_counts[mode] = failure_counts.get(mode, 0) + overlap

        top_failure_modes = [
            {"failure_mode": k, "match_count": v}
            for k, v in sorted(failure_counts.items(), key=lambda x: x[1], reverse=True)[:5]
        ]

    return {
        "total_cases": total_cases,
        "open_cases": open_cases,
        "resolved_cases": resolved_cases,
        "by_priority": by_priority,
        "by_asset_type": by_asset_type,
        "by_site": by_site,
        "avg_resolution_hours": avg_resolution_hours,
        "recent_cases": recent_cases,
        "top_failure_modes": top_failure_modes,
    }
