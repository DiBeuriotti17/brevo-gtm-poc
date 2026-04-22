"""Wedge routing and personalized message generation.

Routes each lead to one of 3 wedges based on detected tech stack.
Generates a draft message with wedge-specific angle + context.
"""
import logging
from src.models import Lead

logger = logging.getLogger(__name__)


WEDGE_RULES = [
    {
        "name": "hubspot_price",
        "check": lambda stack: any("hubspot" in t.lower() and "free" not in t.lower() for t in stack),
        "angle": "3x cheaper than HubSpot, with native WhatsApp included.",
    },
    {
        "name": "fragmented_consolidation",
        "check": lambda stack: len(stack) >= 3,
        "angle": "One tool instead of 4. One bill. One source of truth for customer data.",
    },
    {
        "name": "multichannel_native",
        "check": lambda stack: any(t in stack for t in ["ActiveCampaign", "Klaviyo"]),
        "angle": "Native SMS + WhatsApp + transactional without add-ons.",
    },
]


def assign_wedge(lead: Lead) -> Lead:
    """Assigns the first matching wedge based on tech stack."""
    for rule in WEDGE_RULES:
        if rule["check"](lead.tech_stack):
            lead.wedge = rule["name"]
            lead.wedge_angle = rule["angle"]
            return lead

    # Fallback
    lead.wedge = "generic_multichannel"
    lead.wedge_angle = "All-in-one multichannel platform, priced on volume not contacts."
    return lead


def generate_message(lead: Lead) -> Lead:
    """Generates a personalized draft message referencing the signal + wedge."""
    buyer = next((c for c in lead.contacts if c.role == "primary_buyer"), None)
    if not buyer:
        lead.message_draft = "[No buyer contact found]"
        return lead

    first_name = buyer.name.split()[0]
    stack_display = ", ".join(lead.tech_stack)

    draft = f"""Hey {first_name},

Saw {lead.company_name}'s recent post on LinkedIn pushing your newsletter — clear signal you're investing in owned-audience content.

Looking at your current stack ({stack_display}), {lead.wedge_angle}

Worth a 15-min call to show you the migration path?

— Matys"""

    lead.message_draft = draft
    return lead


def route_batch(leads: list[Lead]) -> list[Lead]:
    """Assigns wedges and generates messages for a batch."""
    routed = []
    for lead in leads:
        lead = assign_wedge(lead)
        lead = generate_message(lead)
        routed.append(lead)
    logger.info(f"Routed {len(routed)} leads with personalized messages")
    return routed
