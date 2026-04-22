"""LLM qualifier. Classifies each post on 3 dimensions.

Real path: Claude Haiku 4.5 via Anthropic API with tool-use (structured output).
Fallback: deterministic heuristic if ANTHROPIC_API_KEY missing or API fails.
"""
import os
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Optional

from src.models import LinkedInPost, Qualification, Lead

logger = logging.getLogger(__name__)


# ── Claude configuration ──────────────────────────────────────────────────
CLAUDE_MODEL = "claude-haiku-4-5-20251001"

QUALIFY_TOOL = {
    "name": "qualify_post",
    "description": (
        "Classify a LinkedIn company post on newsletter intent, business model, and ICP fit for Brevo."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "is_real_newsletter_push": {
                "type": "boolean",
                "description": (
                    "True ONLY if this post is actively promoting a newsletter subscription with a "
                    "clear CTA (subscribe, sign up, join N readers, get it weekly). "
                    "False for passive mentions ('we hit 10k subscribers'), milestone announcements, "
                    "product launches that incidentally mention the newsletter, or non-newsletter posts."
                ),
            },
            "business_model": {
                "type": "string",
                "enum": ["b2b_saas", "b2b_services", "dtc", "agency", "publishing", "other"],
                "description": "Primary business model of the company.",
            },
            "likely_fit": {
                "type": "string",
                "enum": ["high", "medium", "low"],
                "description": (
                    "Fit for Brevo (multichannel marketing platform, priced for 50-500 employee B2B SaaS). "
                    "HIGH = B2B SaaS, 50-500 employees, real newsletter push. "
                    "MEDIUM = B2B with weaker signal or slightly off size. "
                    "LOW = DTC, enterprise, publishing, or no real intent."
                ),
            },
            "reasoning": {
                "type": "string",
                "description": "One-sentence justification of the classification.",
            },
        },
        "required": ["is_real_newsletter_push", "business_model", "likely_fit", "reasoning"],
    },
}


# ── Heuristic fallback ────────────────────────────────────────────────────
INTENT_KEYWORDS = [
    "subscribe", "sign up", "join", "read it weekly", "delivered",
    "our newsletter", "weekly newsletter", "monthly newsletter",
    "our weekly", "our monthly", "subscribers",
]

PASSIVE_KEYWORDS = [
    "milestone", "announcing our", "quarterly update", "readership",
    "editorial team", "hit", "thanks to", "passed",
]


def _qualify_heuristic(post: LinkedInPost) -> Qualification:
    """Deterministic heuristic fallback (no API dependency)."""
    text_lower = post.post_text.lower()
    intent_hits = sum(1 for kw in INTENT_KEYWORDS if kw in text_lower)
    passive_hits = sum(1 for kw in PASSIVE_KEYWORDS if kw in text_lower)
    is_real_push = (intent_hits >= 2 and passive_hits == 0) or intent_hits >= 3

    industry_lower = post.industry.lower()
    if any(k in industry_lower for k in ["saas", "tech", "analytics", "crm", "security", "fintech", "hr tech"]):
        business_model = "b2b_saas"
    elif any(k in industry_lower for k in ["dtc", "retail", "beauty", "footwear"]):
        business_model = "dtc"
    elif "publishing" in industry_lower or "media" in industry_lower:
        business_model = "publishing"
    elif "agency" in industry_lower:
        business_model = "agency"
    elif "services" in industry_lower:
        business_model = "b2b_services"
    else:
        business_model = "other"

    size_fit = post.company_size in ("51-200", "201-500")
    if is_real_push and business_model == "b2b_saas" and size_fit:
        likely_fit = "high"
    elif is_real_push and business_model in ("b2b_saas", "b2b_services"):
        likely_fit = "medium"
    else:
        likely_fit = "low"

    reasoning = (
        f"[heuristic] {intent_hits} intent / {passive_hits} passive keywords; "
        f"{business_model}, size {post.company_size}."
    )
    return Qualification(
        is_real_newsletter_push=is_real_push,
        business_model=business_model,
        likely_fit=likely_fit,
        reasoning=reasoning,
    )


# ── Real LLM call ─────────────────────────────────────────────────────────
def _get_anthropic_client():
    """Returns an Anthropic client if ANTHROPIC_API_KEY is set, else None."""
    from dotenv import load_dotenv
    load_dotenv()
    key = os.getenv("ANTHROPIC_API_KEY", "")
    if not key or not key.startswith("sk-ant"):
        return None
    try:
        from anthropic import Anthropic
        return Anthropic(api_key=key)
    except Exception as e:
        logger.warning(f"Failed to init Anthropic client: {e}")
        return None


def _qualify_llm(post: LinkedInPost, client) -> Optional[Qualification]:
    """Calls Claude Haiku with tool-use for structured output. Returns None on failure.

    Note: post.post_text is attacker-controllable in production (scraped from
    LinkedIn). Tool-use constrains the output to the Qualification schema, so
    the blast radius of a prompt-injection attempt is bounded to classification
    manipulation — no downstream code ever executes LLM-provided text.
    """
    try:
        response = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=400,
            tools=[QUALIFY_TOOL],
            tool_choice={"type": "tool", "name": "qualify_post"},
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Post from {post.company_name} ({post.industry}, "
                        f"{post.company_size} employees, HQ {post.hq_location}):\n\n"
                        f'"{post.post_text}"\n\n'
                        f"Classify this post."
                    ),
                }
            ],
        )
        for block in response.content:
            if getattr(block, "type", None) == "tool_use":
                return Qualification(**block.input)
        logger.warning(f"No tool_use block for {post.company_name}")
        return None
    except Exception as e:
        logger.warning(f"Claude call failed for {post.company_name}: {e}")
        return None


# ── Public API ────────────────────────────────────────────────────────────
def qualify_post(post: LinkedInPost, client=None) -> Lead:
    """Classifies a single post. Uses Claude if client provided, heuristic otherwise."""
    qualification: Optional[Qualification] = None
    if client is not None:
        qualification = _qualify_llm(post, client)
    if qualification is None:
        qualification = _qualify_heuristic(post)
    return Lead(**post.model_dump(), qualification=qualification)


def qualify_batch(
    posts: list[LinkedInPost],
    on_progress: Optional[Callable[[], None]] = None,
) -> tuple[list[Lead], list[Lead], str]:
    """Qualifies a batch of posts in parallel when LLM is available.

    Returns:
        (qualified, rejected, mode) where mode is 'llm' or 'heuristic'.
    """
    client = _get_anthropic_client()
    mode = "llm" if client else "heuristic"

    def _do_one(post: LinkedInPost) -> Lead:
        lead = qualify_post(post, client=client)
        if on_progress:
            on_progress()
        return lead

    if client is not None:
        with ThreadPoolExecutor(max_workers=8) as pool:
            leads = list(pool.map(_do_one, posts))
    else:
        leads = [_do_one(p) for p in posts]

    qualified = [l for l in leads if l.qualification and l.qualification.is_real_newsletter_push]
    rejected = [l for l in leads if l not in qualified]

    logger.info(f"Qualified: {len(qualified)}, Rejected: {len(rejected)} [mode={mode}]")
    return qualified, rejected, mode
