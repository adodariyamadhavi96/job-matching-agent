import json
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from agent.core import JobMatchingAgent
from agent.scorer import JobScorer
from agent.searcher import TavilySearcher
from api.dependencies import get_agent, get_storage
from api.main import app
from models.schemas import AgentResult, CandidateProfile


# --- 1. Tavily Search Integration Test ---
@patch("agent.searcher.requests.post")
def test_tavily_search_returns_results(mock_post, monkeypatch):
    """Mocks Tavily API response and verifies formatting."""

    monkeypatch.setattr("agent.searcher.Config.TAVILY_API_KEY", "test-key", raising=False)

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "results": [
            {
                "title": "Mock Python Job",
                "url": "https://example.com/job",
                "content": "A great Python job.",
                "source": "Example",
                "published_date": "2024-01-01",
            }
        ]
    }
    mock_post.return_value = mock_response

    searcher = TavilySearcher()
    results = searcher.search("Python developer jobs")
    assert len(results) == 1
    assert results[0]["title"] == "Mock Python Job"

    formatted = searcher.format_results_for_llm(results)
    assert "Mock Python Job" in formatted
    assert "https://example.com/job" in formatted


# --- 2. Profile Loading Test ---
def test_profile_loads_from_json(tmp_path, test_profile):
    """Writes a profile to JSON, loads it, and verifies fields."""

    file_path = tmp_path / "example_profile.json"
    file_path.write_text(test_profile.model_dump_json(), encoding="utf-8")

    loaded_profile = CandidateProfile.from_json_file(str(file_path))
    assert loaded_profile.full_name == "Test User"
    assert loaded_profile.experience_years == 5.0
    assert "Python" in loaded_profile.core_skills


# --- 3. Scorer Match Score Test ---
def test_scorer_match_score_range(test_profile, mock_job):
    """Verifies match_score is bounded between 0 and 100."""

    score = JobScorer.compute_match_score(test_profile, mock_job)
    assert isinstance(score, float)
    assert 0.0 <= score <= 100.0


# --- 4. Scorer Hiring Probability Test ---
def test_scorer_hiring_probability_realistic(test_profile, mock_job):
    """Verifies hiring_probability is realistic (capped between 10 and 90)."""

    prob = JobScorer.compute_hiring_probability(test_profile, mock_job, match_score=100.0)
    assert isinstance(prob, float)
    assert 10.0 <= prob <= 90.0
    assert prob not in {0.0, 100.0}


# --- 5. Agent Result Parsing Test ---
def test_agent_result_parsing(mock_llm_response):
    """Mocks LLM JSON, verifies AgentResult parsing and overall_rank sorting."""

    agent = JobMatchingAgent(config=MagicMock())

    result = agent._parse_response(mock_llm_response)
    assert isinstance(result, AgentResult)
    assert result.candidate_name == "Test User"
    assert len(result.jobs) == 2

    result = agent._compute_overall_ranks(result)
    assert result.jobs[0].company_name == "Company B"
    assert result.jobs[1].company_name == "TestCorp"
    assert result.jobs[0].rank == 1
    assert result.jobs[1].rank == 2


# --- 6. Storage Save and Load Test ---
def test_storage_save_and_load(test_db_storage, mock_llm_response):
    """Saves a result to SQLite DB, loads it back, and verifies fields."""

    agent = JobMatchingAgent(config=MagicMock())
    result = agent._parse_response(mock_llm_response)

    run_id = test_db_storage.save_result(result)
    assert run_id > 0

    loaded_result = test_db_storage.load_result(run_id)
    assert loaded_result is not None
    assert loaded_result.candidate_name == "Test User"
    assert len(loaded_result.jobs) == 2
    assert loaded_result.jobs[0].job_title == "Senior Python Developer"


# --- 7. API Health Endpoint Test ---
def test_api_health_endpoint():
    """Uses FastAPI TestClient to verify the health check endpoint."""

    client = TestClient(app)
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "version" in data


# --- 8. API Run with Mock Agent Test ---
def test_api_run_with_mock_agent(test_profile, test_db_storage, mock_llm_response):
    """Mocks JobMatchingAgent.run() and tests POST /api/run."""

    mock_agent = MagicMock()
    dummy_result = AgentResult.model_validate_json(mock_llm_response)
    mock_agent.run.return_value = dummy_result

    app.dependency_overrides[get_agent] = lambda: mock_agent
    app.dependency_overrides[get_storage] = lambda: test_db_storage

    client = TestClient(app)
    response = client.post("/api/run", json=test_profile.model_dump())

    assert response.status_code == 200
    data = response.json()
    assert data["candidate_name"] == "Test User"
    assert "jobs" in data
    assert len(data["jobs"]) == 2

    app.dependency_overrides.clear()
