"""Enrichment waterfall. Adds contacts, tech stack, funding data to leads.

Tech stack lookup strategy (waterfall, matches production pattern):
  1. BuiltWith API v21 (real API call)
  2. Curated per-domain cache (data/raw/tech_stacks.json) — built from public sources
  3. Random synthetic pattern (last resort)

Contacts + funding: synthetic for POC (production = Clay waterfall with
Apollo + Hunter email-finder + Crunchbase funding API).
"""
import json
import os
import random
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Optional

from src.models import Lead, Contact

logger = logging.getLogger(__name__)


# ── Synthetic contact generation (production = Hunter + Apollo) ───────────
FIRST_NAMES = [
    "Sarah", "Mike", "Jessica", "David", "Emily", "Alex", "Rachel",
    "Tom", "Nina", "James", "Olivia", "Daniel", "Sophia", "Marcus",
    "Laura", "Ethan", "Maya", "Ryan", "Priya", "Chris",
]

LAST_NAMES = [
    "Chen", "Miller", "Johnson", "Rodriguez", "Kim", "Patel", "Brooks",
    "Nguyen", "Williams", "Singh", "Garcia", "Thompson", "Liu", "Davis",
    "Anderson", "Martinez", "Lee", "Taylor", "Wilson", "Cohen",
]

SYNTHETIC_STACK_PATTERNS = [
    ["HubSpot Professional", "Intercom"],
    ["HubSpot Marketing", "Zendesk", "Calendly"],
    ["Mailchimp", "Intercom", "Twilio", "HubSpot CRM Free"],
    ["ConvertKit", "Intercom", "Airtable"],
    ["ActiveCampaign", "Calendly", "Typeform"],
]


def _generate_name() -> str:
    return f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"


def _generate_email(name: str, domain: str) -> str:
    first, last = name.lower().split(" ", 1)
    return f"{first}.{last}@{domain}"


# ── Curated tech stack cache (production = BuiltWith + Wappalyzer) ────────
_CURATED_STACKS: Optional[dict[str, list[str]]] = None


def _load_curated_stacks() -> dict[str, list[str]]:
    """Loads curated per-domain tech stacks from disk (cached)."""
    global _CURATED_STACKS
    if _CURATED_STACKS is None:
        path = Path("data/raw/tech_stacks.json")
        if path.exists():
            with open(path) as f:
                raw = json.load(f)
            _CURATED_STACKS = {k: v for k, v in raw.items() if not k.startswith("_")}
        else:
            _CURATED_STACKS = {}
    return _CURATED_STACKS


# ── Real BuiltWith tech-stack lookup ──────────────────────────────────────
RELEVANT_CATEGORY_KEYWORDS = [
    "marketing", "email", "crm", "customer", "chat",
    "analytics", "advertising", "retargeting", "automation", "sms",
]


def _redact_key(message: str, api_key: str) -> str:
    """BuiltWith passes the API key as a URL query param, which httpx echoes
    back in error messages. Strip it so logs/error trackers don't leak it.
    """
    if api_key and api_key in message:
        return message.replace(api_key, "***REDACTED***")
    return message


def _check_builtwith_health(api_key: str) -> tuple[bool, str]:
    """Checks BuiltWith health once at startup. Returns (is_healthy, reason).

    BuiltWith returns 200 even when out of credits — we need to parse the
    Errors field to detect depleted allocation.
    """
    try:
        import httpx
        response = httpx.get(
            "https://api.builtwith.com/v21/api.json",
            params={"KEY": api_key, "LOOKUP": "example.com"},
            timeout=10.0,
        )
        if response.status_code != 200:
            return False, f"HTTP {response.status_code}"
        data = response.json()
        errors = data.get("Errors") or []
        if errors:
            return False, errors[0].get("Message", "unknown error")
        if not data.get("Results"):
            return False, "no results returned"
        return True, "ok"
    except Exception as e:
        return False, _redact_key(str(e), api_key)


def _fetch_builtwith(domain: str, api_key: str, timeout: float = 15.0) -> list[str]:
    """Fetches tech stack via BuiltWith API v21. Silent failure returns []."""
    try:
        import httpx
        response = httpx.get(
            "https://api.builtwith.com/v21/api.json",
            params={"KEY": api_key, "LOOKUP": domain},
            timeout=timeout,
        )
        response.raise_for_status()
        data = response.json()
    except Exception as e:
        logger.debug(f"BuiltWith lookup failed for {domain}: {_redact_key(str(e), api_key)}")
        return []

    # Short-circuit on depleted-quota style errors
    if data.get("Errors"):
        return []

    # Response shape: Results[].Result.Paths[].Technologies[]
    seen: dict[str, bool] = {}
    for result in data.get("Results", []):
        result_obj = result.get("Result") or {}
        for path in result_obj.get("Paths", []) or []:
            for tech in path.get("Technologies", []) or []:
                name = tech.get("Name")
                if not name:
                    continue
                cats = [c.lower() for c in (tech.get("Categories") or [])]
                cat_text = " ".join(cats)
                is_relevant = any(kw in cat_text for kw in RELEVANT_CATEGORY_KEYWORDS)
                seen[name] = seen.get(name, False) or is_relevant

    relevant = [n for n, r in seen.items() if r]
    other = [n for n, r in seen.items() if not r]
    return relevant[:6] if relevant else other[:5]


# ── Public API ────────────────────────────────────────────────────────────
def enrich_lead(
    lead: Lead,
    builtwith_key: Optional[str] = None,
    builtwith_healthy: bool = False,
) -> Lead:
    """Enriches a single lead. Tech stack via BuiltWith → curated → synthetic waterfall."""
    # Contacts (synthetic)
    buyer_name = _generate_name()
    champion_name = _generate_name()
    contacts = [
        Contact(
            role="primary_buyer",
            name=buyer_name,
            title="VP Marketing",
            email=_generate_email(buyer_name, lead.company_domain),
            email_verified=True,
        ),
        Contact(
            role="champion",
            name=champion_name,
            title=random.choice(["CRM Manager", "Email Marketing Manager", "Lifecycle Marketing Manager"]),
            email=_generate_email(champion_name, lead.company_domain),
            email_verified=True,
        ),
    ]

    # Tech-stack waterfall
    tech_stack: list[str] = []
    if builtwith_key and builtwith_healthy:
        tech_stack = _fetch_builtwith(lead.company_domain, builtwith_key)
    if not tech_stack:
        curated = _load_curated_stacks()
        tech_stack = curated.get(lead.company_domain, [])
    if not tech_stack:
        tech_stack = random.choice(SYNTHETIC_STACK_PATTERNS)

    # Funding signal (synthetic)
    recent_funding = random.choices([True, False], weights=[0.6, 0.4])[0]

    lead.contacts = contacts
    lead.tech_stack = tech_stack
    lead.recent_funding = recent_funding
    return lead


def enrich_batch(
    leads: list[Lead],
    on_progress: Optional[Callable[[], None]] = None,
) -> tuple[list[Lead], str]:
    """Enriches a batch. Returns (enriched, mode).

    mode = 'builtwith' if BuiltWith API is healthy (real calls)
         = 'curated'   if BuiltWith is unhealthy but curated stack data exists
         = 'synthetic' if no data sources available
    """
    from dotenv import load_dotenv
    load_dotenv()
    api_key = os.getenv("BUILTWITH_API_KEY") or None

    builtwith_healthy = False
    health_reason = ""
    if api_key:
        builtwith_healthy, health_reason = _check_builtwith_health(api_key)
        if not builtwith_healthy:
            logger.warning(f"BuiltWith unavailable: {health_reason}. Falling back to curated cache.")

    curated = _load_curated_stacks()
    if builtwith_healthy:
        mode = "builtwith"
    elif curated:
        mode = "curated"
    else:
        mode = "synthetic"

    def _do_one(lead: Lead) -> Lead:
        result = enrich_lead(lead, builtwith_key=api_key, builtwith_healthy=builtwith_healthy)
        if on_progress:
            on_progress()
        return result

    # Only parallelize when hitting a real API
    if builtwith_healthy:
        with ThreadPoolExecutor(max_workers=5) as pool:
            enriched = list(pool.map(_do_one, leads))
    else:
        enriched = [_do_one(l) for l in leads]

    logger.info(f"Enriched {len(enriched)} leads [mode={mode}]")
    return enriched, mode
