"""Pydantic models. Part 1 = what the LLM returns, Part 2 = the final validated brief."""
from typing import Literal

from pydantic import BaseModel, Field

Confidence = Literal["High", "Medium", "Low"]
Outlook = Literal["Favourable", "Competitive", "Hard to fill"]


# ---------------------------------------------------------------- LLM-facing
class RequestAssessment(BaseModel):
    """Is the hiring request clear enough to search? If not, what should we ask?"""
    is_clear: bool = Field(description="True if role and location are specific enough to search")
    questions: list[str] = Field(default_factory=list, description="0-3 short clarifying questions")
    role: str = Field(description="Best-interpretation job title (e.g. 'Software Engineer')")
    location: str = Field(description="Best-interpretation location (city, state or country)")
    country_code: str = Field(description="Supported two-letter country code: gb us at au be br ca ch de es fr in it mx nl nz pl sg za")
    seniority: str = Field(default="", description="junior / mid / senior / lead, or empty")
    assumptions: list[str] = Field(default_factory=list, description="Assumptions made")


class SearchPlan(BaseModel):
    title_variants: list[str] = Field(description="2-4 close job-title variants to search")
    broader_titles: list[str] = Field(description="1-3 broader titles used if the first search is thin")
    location_query: str = Field(description="Location string for the search")
    broader_location: str = Field(description="Wider location (e.g. the country or state); empty = whole country")
    country_code: str
    max_days_old: int = Field(description="Only postings newer than this many days (7-90)")


class PostingSkills(BaseModel):
    id: int
    skills: list[str] = Field(description="Technical/professional skills or tools named in the posting, canonical spelling")


class BatchSkills(BaseModel):
    items: list[PostingSkills]


class BriefNarrative(BaseModel):
    summary: str = Field(description="2-3 sentences on the market for this role and location")
    recommended_title: str
    outlook: Outlook
    outlook_reason: str = Field(description="One line, grounded in the supplied numbers")


# --------------------------------------------------------------- Final output
class Insight(BaseModel):
    statement: str
    confidence: Confidence
    evidence_count: int = Field(description="Number of postings behind this insight")
    confidence_reason: str


class SalaryBand(BaseModel):
    low: float
    median: float
    high: float
    currency: str
    period: str = "year"


class Recommendations(BaseModel):
    job_title: str
    salary_band: SalaryBand | None = None
    top_skills: list[str]


class HiringOutlook(BaseModel):
    rating: Outlook
    reason: str


class RunNotes(BaseModel):
    questions_asked: list[str]
    answers_given: list[str]
    search_attempts: int
    queries_run: list[str]
    postings_fetched: int
    postings_analysed: int
    skill_extraction: str
    assumptions: list[str]
    warnings: list[str]


class MarketBrief(BaseModel):
    role: str
    location: str
    summary: str
    insights: list[Insight]
    recommendations: Recommendations
    hiring_outlook: HiringOutlook
    top_employers: list[dict]
    top_skills: list[dict]
    sample_postings: list[dict] = Field(description="Real posting links so numbers can be checked")
    run_notes: RunNotes
