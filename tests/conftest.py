import json
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from models.schemas import AgentResult, CandidateProfile, JobListing
from utils.storage import ResultStorage


@pytest.fixture
def test_profile() -> CandidateProfile:
    """Returns a mock CandidateProfile for testing."""

    return CandidateProfile(
        full_name="Test User",
        current_role="Software Engineer",
        target_role="Senior Python Developer",
        experience_years=5.0,
        core_skills=["Python", "FastAPI", "Pytest"],
        programming_languages=["Python"],
        frameworks_tools=["FastAPI", "Docker"],
        education="B.S. Computer Science",
        certifications=["AWS Certified Developer"],
        location="Remote",
        location_preference="Remote",
        expected_salary_min=100000,
        expected_salary_max=150000,
        salary_currency="USD",
        work_mode_preference="Remote",
        industry_preference=["Tech"],
        seniority_level="Senior",
        notice_period_days=30,
        key_achievements=["Improved API latency by 40%"],
        portfolio_url="https://example.com/portfolio",
    )


@pytest.fixture
def mock_job() -> JobListing:
    """Returns a mock JobListing for testing."""

    return JobListing(
        rank=1,
        company_name="TestCorp",
        company_size="100-500",
        company_stage="Series B",
        company_valuation="Unknown",
        company_hq="NY",
        company_founded="2020",
        job_title="Senior Python Developer",
        job_id="job-123",
        department="Engineering",
        location="Remote",
        work_mode="Remote",
        salary_range="120000-140000",
        apply_link="http://example.com",
        career_page="http://example.com/careers",
        posted_date="Today",
        open_vacancies=2,
        match_score=85.0,
        hiring_probability=75.0,
        overall_rank=80.0,
        skills_matched=["Python", "FastAPI"],
        skills_gap=["Docker"],
        why_fit="Great match",
        interview_process="Standard",
        interview_rounds=3,
        avg_interview_days=14,
        application_tip="Apply early",
        resume_keywords=["Python", "FastAPI", "API"],
        culture_note="Fast paced",
        benefits="Health, 401k",
        urgency="High",
        deadline="None",
    )


@pytest.fixture
def mock_llm_response(mock_job: JobListing) -> str:
    """Returns a valid JSON string simulating an LLM response."""

    data = {
        "candidate_name": "Test User",
        "agent_summary": "Strong candidate for Python roles.",
        "market_demand": "High",
        "market_insight": "Good market.",
        "avg_salary_range": "100k-150k",
        "total_active_jobs": 50,
        "searched_platforms": ["Mock Search"],
        "candidate_strengths": ["Python", "FastAPI"],
        "candidate_gaps": ["Docker"],
        "jobs": [
            mock_job.model_dump(),
            JobListing(
                rank=2,
                company_name="Company B",
                company_size="10",
                company_stage="Seed",
                company_valuation="Unknown",
                company_hq="SF",
                company_founded="2021",
                job_title="Python Engineer",
                job_id="job-456",
                department="Engineering",
                location="Remote",
                work_mode="Remote",
                salary_range="110000-130000",
                apply_link="http://example.com/b",
                career_page="http://example.com/careers",
                posted_date="Yesterday",
                open_vacancies=1,
                match_score=90.0,
                hiring_probability=80.0,
                overall_rank=85.0,
                skills_matched=["Python"],
                skills_gap=["Kubernetes"],
                why_fit="Strong Python experience",
                interview_process="Two rounds",
                interview_rounds=2,
                avg_interview_days=10,
                application_tip="Tailor your resume",
                resume_keywords=["Python", "Microservices"],
                culture_note="Collaborative",
                benefits="Health, PTO",
                urgency="Medium",
                deadline="30 days",
            ).model_dump(),
        ],
        "top_strategies": ["Leverage Python expertise", "Highlight remote experience"],
        "quick_wins": ["Update resume with FastAPI projects"],
        "profile_score": 8,
        "profile_improvement_tips": ["Add Docker accomplishments"],
    }
    return json.dumps(data, default=str)


@pytest.fixture
def test_db_storage(tmp_path) -> ResultStorage:
    """Provides a ResultStorage instance backed by a temporary SQLite file."""

    db_file = tmp_path / "test_results.db"
    storage = ResultStorage(str(db_file))
    yield storage
    # tmp_path cleanup handled by pytest
