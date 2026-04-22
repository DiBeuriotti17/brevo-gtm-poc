"""Pydantic models for canonical data shapes."""
from pydantic import BaseModel, Field
from typing import Literal, Optional


class LinkedInPost(BaseModel):
    company_name: str
    company_linkedin_url: str
    company_domain: str
    company_size: str
    industry: str
    hq_location: str
    post_date: str
    post_text: str
    post_url: str


class Qualification(BaseModel):
    is_real_newsletter_push: bool
    business_model: Literal["b2b_saas", "b2b_services", "dtc", "agency", "publishing", "other"]
    likely_fit: Literal["high", "medium", "low"]
    reasoning: str


class Contact(BaseModel):
    role: Literal["primary_buyer", "champion"]
    name: str
    title: str
    email: str
    email_verified: bool


class Lead(BaseModel):
    # From scraping
    company_name: str
    company_linkedin_url: str
    company_domain: str
    company_size: str
    industry: str
    hq_location: str
    post_date: str
    post_text: str
    post_url: str

    # From qualification
    qualification: Optional[Qualification] = None

    # From enrichment
    contacts: list[Contact] = Field(default_factory=list)
    tech_stack: list[str] = Field(default_factory=list)
    recent_funding: Optional[bool] = None

    # From scoring
    priority: Optional[Literal["HIGH", "MEDIUM", "LOW"]] = None
    score_reasons: list[str] = Field(default_factory=list)

    # From routing
    wedge: Optional[str] = None
    wedge_angle: Optional[str] = None
    message_draft: Optional[str] = None
