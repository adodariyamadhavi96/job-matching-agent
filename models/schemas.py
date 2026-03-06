from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from pydantic import BaseModel, Field, ConfigDict


class CandidateProfile(BaseModel):
    """Blueprint for a candidate's professional profile and preferences."""

    model_config = ConfigDict(populate_by_name=True)

    full_name: str
    current_role: str
    target_role: str
    experience_years: float
    core_skills: List[str] = Field(default_factory=list)
    programming_languages: List[str] = Field(default_factory=list)
    frameworks_tools: List[str] = Field(default_factory=list)
    education: str
    certifications: List[str] = Field(default_factory=list)
    location: str
    location_preference: str
    expected_salary_min: int
    expected_salary_max: int
    salary_currency: str = "INR"
    work_mode_preference: str
    industry_preference: List[str] = Field(default_factory=list)
    seniority_level: str
    notice_period_days: int
    key_achievements: List[str] = Field(default_factory=list)
    portfolio_url: Optional[str] = None

    @classmethod
    def from_json_file(cls, path: str) -> "CandidateProfile":
        """Loads a candidate profile directly from a JSON file path."""
        file_path = Path(path)
        if not file_path.exists():
            raise FileNotFoundError(f"Profile JSON not found at: {path}")

        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        return cls.model_validate(data)


class JobListing(BaseModel):
    """Blueprint for a matched job, detailing the company, role, and fit metrics."""

    rank: int
    company_name: str
    company_size: str
    company_stage: str
    company_valuation: str
    company_hq: str
    company_founded: str
    job_title: str
    job_id: Optional[str] = None
    department: str
    location: str
    work_mode: str
    salary_range: str
    apply_link: str
    career_page: str
    posted_date: str
    open_vacancies: Optional[int] = None

    match_score: float = Field(ge=0.0, le=100.0)
    hiring_probability: float = Field(ge=0.0, le=100.0)
    overall_rank: float

    skills_matched: List[str] = Field(default_factory=list)
    skills_gap: List[str] = Field(default_factory=list)
    why_fit: str
    interview_process: str
    interview_rounds: int
    avg_interview_days: int
    application_tip: str
    resume_keywords: List[str] = Field(default_factory=list)
    culture_note: str
    benefits: Optional[str] = None
    urgency: str
    deadline: str


class AgentResult(BaseModel):
    """Blueprint for the final dashboard output containing market insights and jobs."""

    timestamp: datetime = Field(default_factory=datetime.now)
    candidate_name: str
    agent_summary: str
    market_demand: str
    market_insight: str
    avg_salary_range: str
    total_active_jobs: int
    searched_platforms: List[str] = Field(default_factory=list)
    candidate_strengths: List[str] = Field(default_factory=list)
    candidate_gaps: List[str] = Field(default_factory=list)
    jobs: List[JobListing] = Field(default_factory=list)
    top_strategies: List[str] = Field(default_factory=list)
    quick_wins: List[str] = Field(default_factory=list)

    profile_score: int = Field(ge=0, le=10)
    profile_improvement_tips: List[str] = Field(default_factory=list)

    def to_json(self, path: str) -> None:
        """Saves the entire AgentResult object to a JSON file."""
        file_path = Path(path)
        file_path.parent.mkdir(parents=True, exist_ok=True)

        with open(file_path, "w", encoding="utf-8") as f:
            f.write(self.model_dump_json(indent=4))

    def top_jobs(self, n: int = 5) -> List[JobListing]:
        """Returns the top 'n' jobs sorted by their overall rank in descending order."""
        sorted_jobs = sorted(self.jobs, key=lambda j: j.overall_rank, reverse=True)
        return sorted_jobs[:n]


class SearchQuery(BaseModel):
    """Blueprint to track what the Tavily searcher is querying."""

    query_text: str
    platform: str
    timestamp: datetime = Field(default_factory=datetime.now)
    results_count: int
