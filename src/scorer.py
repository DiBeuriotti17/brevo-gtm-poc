"""Scoring rules. Assigns HIGH/MEDIUM/LOW priority based on explicit criteria.

Rules are intentionally simple and explainable — GTM engineers optimize for
auditable logic, not ML black boxes.
"""
import logging
from src.models import Lead

logger = logging.getLogger(__name__)


def score_lead(lead: Lead) -> Lead:
    """Applies 3 scoring criteria and assigns priority.

    Criteria (each adds 1 point):
    - Recent funding within last 12 months
    - Detected stack matches pain profile (HubSpot or 3+ fragmented tools)
    - Company size in ICP range (50-300 employees, represented as 51-200 or 201-500)
    """
    hits = 0
    reasons = []

    # Rule 1: Recent funding
    if lead.recent_funding:
        hits += 1
        reasons.append("recent_funding")

    # Rule 2: Stack pain profile
    has_hubspot = any("hubspot" in tool.lower() and "free" not in tool.lower() for tool in lead.tech_stack)
    is_fragmented = len(lead.tech_stack) >= 3
    if has_hubspot or is_fragmented:
        hits += 1
        reasons.append("stack_pain_detected")

    # Rule 3: Company size in ICP
    if lead.company_size in ("51-200", "201-500"):
        hits += 1
        reasons.append("ideal_company_size")

    # Priority assignment
    if hits == 3:
        priority = "HIGH"
    elif hits == 2:
        priority = "MEDIUM"
    else:
        priority = "LOW"

    lead.priority = priority
    lead.score_reasons = reasons
    return lead


def score_batch(leads: list[Lead]) -> list[Lead]:
    """Scores a batch of enriched leads."""
    scored = [score_lead(lead) for lead in leads]
    high = len([l for l in scored if l.priority == "HIGH"])
    medium = len([l for l in scored if l.priority == "MEDIUM"])
    low = len([l for l in scored if l.priority == "LOW"])
    logger.info(f"Scored: HIGH={high}, MEDIUM={medium}, LOW={low}")
    return scored
