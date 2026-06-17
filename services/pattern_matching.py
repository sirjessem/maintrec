"""Pattern matching engine – matches symptoms against historical cases and knowledge rules."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from models.case_model import Case
from models.knowledge_rule import KnowledgeRule


def find_similar_cases(
    session: Session,
    symptom_tags: list[str],
    asset_type_code: str | None = None,
    limit: int = 10,
) -> list[dict]:
    """Find closed/resolved cases whose symptom tags overlap with input tags.

    Scores each case by tag overlap ratio plus bonuses for same asset type and quick resolution.

    Returns list of dicts sorted by similarity_pct descending.
    """
    if not symptom_tags:
        return []

    # Only look at resolved/closed cases that have symptoms with tags
    stmt = (
        select(Case)
        .where(
            Case.status.in_(["resolved", "closed"]),
        )
    )
    cases = session.execute(stmt).scalars().all()

    results: list[dict] = []
    input_tag_set = set(symptom_tags)
    input_tag_count = len(input_tag_set)

    for case in cases:
        # Collect symptom tags from this case's symptoms
        case_tags = {
            s.symptom_tag
            for s in case.symptoms
            if s.symptom_tag
        }
        matching = input_tag_set & case_tags
        matching_count = len(matching)

        if matching_count == 0:
            continue

        # Base similarity score
        similarity_pct = (matching_count / input_tag_count) * 100

        # Bonus: same asset type
        try:
            case_asset_type_code = case.asset.asset_type.code if case.asset and case.asset.asset_type else None
        except Exception:
            case_asset_type_code = None

        if asset_type_code and case_asset_type_code == asset_type_code:
            similarity_pct += 10

        # Bonus: resolved within 24 hours
        if case.reported_at and case.resolved_at:
            reported = case.reported_at
            resolved = case.resolved_at
            # Normalize naive datetimes to UTC-aware for comparison
            if reported.tzinfo is None:
                reported = reported.replace(tzinfo=timezone.utc)
            if resolved.tzinfo is None:
                resolved = resolved.replace(tzinfo=timezone.utc)
            delta = resolved - reported
            if delta <= timedelta(hours=24):
                similarity_pct += 5

        # Determine asset tag name and site name
        try:
            asset_tag_name = case.asset.tag_name if case.asset else None
        except Exception:
            asset_tag_name = None
        try:
            site_name = case.asset.site.name if (case.asset and case.asset.site) else None
        except Exception:
            site_name = None

        results.append({
            "case_number": case.case_number,
            "title": case.title,
            "asset_tag_name": asset_tag_name,
            "site_name": site_name,
            "similarity_pct": round(similarity_pct, 1),
            "matching_tags": sorted(list(matching)),
            "resolution_summary": case.resolution_summary,
            "reported_at": case.reported_at.isoformat() if case.reported_at else None,
        })

    results.sort(key=lambda r: r["similarity_pct"], reverse=True)
    return results[:limit]


def match_knowledge_rules(
    session: Session,
    symptom_tags: list[str],
    asset_type_code: str | None = None,
) -> list[dict]:
    """Match active knowledge rules where any rule symptom_tags overlap with input tags.

    Scores by overlap ratio plus bonus for matching asset type.
    Returns list of dicts sorted by (relevance_pct * confidence_score / 100) descending.
    """
    if not symptom_tags:
        return []

    # Fetch all active knowledge rules
    stmt = select(KnowledgeRule).where(
        KnowledgeRule.is_active == True,  # noqa: E712
        KnowledgeRule.symptom_tags.isnot(None),
    )
    rules = session.execute(stmt).scalars().all()

    input_tag_set = set(symptom_tags)
    results: list[dict] = []

    for rule in rules:
        rule_tags = rule.symptom_tags if isinstance(rule.symptom_tags, list) else []
        rule_tag_set = set(rule_tags)
        overlapping = input_tag_set & rule_tag_set

        if not overlapping:
            continue

        rule_tag_count = len(rule_tag_set) if rule_tag_set else 1
        relevance_pct = (len(overlapping) / rule_tag_count) * 100

        # Bonus: matching asset type
        if asset_type_code and rule.asset_type_id:
            try:
                if rule.asset_type and rule.asset_type.code == asset_type_code:
                    relevance_pct += 15
            except Exception:
                pass

        confidence = rule.confidence_score or 70
        sort_score = (relevance_pct * confidence) / 100

        results.append({
            "rule_code": rule.rule_code,
            "failure_mode": rule.failure_mode,
            "confidence_score": confidence,
            "relevance_pct": round(relevance_pct, 1),
            "recommended_actions": rule.recommended_actions or [],
            "resolution_pattern": rule.resolution_pattern,
            "_sort_score": sort_score,
        })

    results.sort(key=lambda r: r["_sort_score"], reverse=True)

    # Remove internal sort key before returning
    for item in results:
        item.pop("_sort_score", None)

    return results


def analyze_case(session: Session, case_id: int) -> dict:
    """Analyze a case by combining similar historical cases and knowledge base matches.

    Loads the case with its symptoms, runs both matching engines, and produces
    an overall recommendation string.
    """
    case = session.get(Case, case_id)
    if not case:
        return {
            "similar_cases": [],
            "matched_rules": [],
            "overall_recommendation": "Case not found.",
        }

    # Collect symptom tags
    symptom_tags = [s.symptom_tag for s in case.symptoms if s.symptom_tag]

    # Determine asset type code
    asset_type_code: str | None = None
    try:
        if case.asset and case.asset.asset_type:
            asset_type_code = case.asset.asset_type.code
    except Exception:
        pass

    similar_cases = find_similar_cases(session, symptom_tags, asset_type_code)
    matched_rules = match_knowledge_rules(session, symptom_tags, asset_type_code)

    # Build overall recommendation
    parts: list[str] = []

    if matched_rules and matched_rules[0].get("failure_mode"):
        top_rule = max(matched_rules, key=lambda r: r["confidence_score"])
        parts.append(
            f"Likely failure mode: {top_rule['failure_mode']} "
            f"(confidence {top_rule['confidence_score']}%)."
        )

    if similar_cases and similar_cases[0].get("resolution_summary"):
        top_case = similar_cases[0]
        parts.append(
            f"Best historical match ({top_case['similarity_pct']}%): "
            f"{top_case['case_number']} — {top_case['resolution_summary']}."
        )

    if not parts:
        # Fallback: recommend manual review
        failure_modes = [r.get("failure_mode", "") for r in matched_rules if r.get("failure_mode")]
        if failure_modes:
            parts.append(
                f"No exact historical match. Knowledge rules suggest: "
                + "; ".join(failure_modes[:3]) + "."
            )
        else:
            parts.append(
                "No matching patterns found. Manual investigation recommended."
            )

    overall_recommendation = " ".join(parts)

    return {
        "similar_cases": similar_cases,
        "matched_rules": matched_rules,
        "overall_recommendation": overall_recommendation,
    }
