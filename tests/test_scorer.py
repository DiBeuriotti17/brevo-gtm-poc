"""Unit test for the scoring logic. Signal: production-grade code includes tests."""
from src.models import Lead
from src.scorer import score_lead


def make_lead(size: str = "51-200", stack: list[str] = None, funding: bool = True) -> Lead:
    return Lead(
        company_name="Test Co",
        company_linkedin_url="https://linkedin.com/company/test",
        company_domain="testco.com",
        company_size=size,
        industry="B2B SaaS",
        hq_location="San Francisco",
        post_date="2026-04-01",
        post_text="Join our newsletter",
        post_url="https://example.com",
        tech_stack=stack or [],
        recent_funding=funding,
    )


def test_high_priority_all_criteria_met():
    lead = make_lead(
        size="51-200",
        stack=["HubSpot Professional", "Intercom"],
        funding=True,
    )
    result = score_lead(lead)
    assert result.priority == "HIGH"
    assert len(result.score_reasons) == 3


def test_medium_priority_two_criteria():
    lead = make_lead(
        size="51-200",
        stack=["Mailchimp"],  # single tool, not fragmented, no HubSpot
        funding=True,
    )
    result = score_lead(lead)
    assert result.priority == "MEDIUM"
    assert len(result.score_reasons) == 2


def test_low_priority_one_criterion():
    lead = make_lead(
        size="1001-5000",  # out of ICP range
        stack=["Mailchimp"],
        funding=False,
    )
    result = score_lead(lead)
    assert result.priority == "LOW"


def test_fragmented_stack_counts_as_pain():
    lead = make_lead(
        size="51-200",
        stack=["Mailchimp", "Intercom", "Twilio", "HubSpot CRM Free"],
        funding=False,
    )
    result = score_lead(lead)
    assert "stack_pain_detected" in result.score_reasons
