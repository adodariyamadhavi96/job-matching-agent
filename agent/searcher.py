from __future__ import annotations

import logging
import os
import time
from datetime import datetime
from typing import Any, Dict, List

import requests

from config import Config
from models.schemas import CandidateProfile, JobListing


logger = logging.getLogger(__name__)


class TavilySearcher:
    """Handles web search operations using the Tavily Search API."""

    def __init__(self):
        self.api_key = Config.TAVILY_API_KEY
        self.endpoint = "https://api.tavily.com/search"
        self.headers = {
            "Content-Type": "application/json",
            "X-Tavily-Key": self.api_key,
        }
        self.last_request_time = 0.0
        self._cache: Dict[str, List[Dict[str, Any]]] = {}

    def _enforce_rate_limit(self) -> None:
        """Ensures respectful pacing for the Tavily free tier."""
        elapsed = time.time() - self.last_request_time
        if elapsed < 0.5:
            time.sleep(0.5 - elapsed)
        self.last_request_time = time.time()

    def search(self, query: str, count: int = 10) -> List[Dict[str, Any]]:
        """Calls the Tavily API to execute a search query with retries and caching."""
        cache_key = f"{query}_{count}"
        if cache_key in self._cache:
            logger.info("Cache hit for query: '%s'", query)
            return self._cache[cache_key]

        if not self.api_key or self.api_key == "your_tavily_api_key_here":
            results = self._mock_results(query=query, count=count)
            self._cache[cache_key] = results
            return results

        payload = {
            "api_key": self.api_key,
            "query": query,
            "search_depth": "advanced",
            "max_results": count,
        }

        max_retries = 3
        for attempt in range(max_retries):
            self._enforce_rate_limit()
            try:
                response = requests.post(
                    self.endpoint,
                    headers=self.headers,
                    json=payload,
                    timeout=15,
                )
                response.raise_for_status()
                data = response.json()

                results = data.get("results", [])
                logger.info("Tavily query '%s' returned %s results.", query, len(results))

                self._cache[cache_key] = results
                return results

            except requests.exceptions.RequestException as exc:
                logger.error(
                    "Attempt %s/%s failed for query '%s': %s",
                    attempt + 1,
                    max_retries,
                    query,
                    exc,
                )
                if attempt < max_retries - 1:
                    backoff = min(2 ** attempt, 8)
                    time.sleep(backoff)
                else:
                    logger.error("All retries exhausted for query '%s'.", query)
                    self._cache[cache_key] = []
                    return []

        self._cache[cache_key] = []
        return []

    def search_jobs_for_profile(self, profile: CandidateProfile) -> List[Dict[str, Any]]:
        """Generates smart queries based on the profile, searches, and deduplicates results."""
        current_year = datetime.now().year
        target_role = profile.target_role
        location = profile.location_preference or profile.location
        industry = profile.industry_preference[0] if profile.industry_preference else "Tech"
        seniority = profile.seniority_level

        top_skill = profile.core_skills[0] if profile.core_skills else ""
        second_skill = profile.core_skills[1] if len(profile.core_skills) > 1 else ""

        queries = [
            f"{target_role} jobs {location} {current_year}",
            f"{target_role} {top_skill} hiring {current_year}",
            f"{target_role} remote roles {current_year}",
            f"best companies hiring {target_role} {current_year}",
            f"{target_role} {industry} opportunities {current_year}",
            f"{target_role} {second_skill} vacancy {current_year}",
        ]

        queries = [" ".join(q.split()) for q in queries if q.strip()]

        all_results: Dict[str, Dict[str, Any]] = {}
        for query in queries:
            for result in self.search(query, count=10):
                url = result.get("url")
                if url and url not in all_results:
                    all_results[url] = result

        merged_results = list(all_results.values())
        logger.info("Total unique Tavily search results gathered: %s", len(merged_results))
        return merged_results[:50]

    def format_results_for_llm(self, results: List[Dict[str, Any]]) -> str:
        """Formats the raw search results into a clean text block for the LLM prompt."""
        formatted_strings: List[str] = []

        for idx, res in enumerate(results, start=1):
            title = res.get("title", "No Title")
            url = res.get("url", "No URL")
            snippet = res.get("content") or res.get("snippet") or "No Description"

            formatted_entry = (
                f"Result #{idx}\n"
                f"Title: {title}\n"
                f"URL: {url}\n"
                f"Description: {snippet}\n"
                f"{'-' * 40}"
            )
            formatted_strings.append(formatted_entry)

        return "\n".join(formatted_strings)

    def get_cache_stats(self) -> Dict[str, int]:
        """Returns statistics about the cached queries."""
        return {"cached_queries_count": len(self._cache)}

    def results_to_job_listings(self, results: List[Dict[str, Any]]) -> List[JobListing]:
        """Converts raw Tavily results into JobListing models (with placeholders)."""
        job_listings: List[JobListing] = []

        for idx, res in enumerate(results, start=1):
            title = res.get("title") or "Unknown role"
            url_value = res.get("url") or ""
            description = res.get("content") or res.get("snippet") or "Unknown"

            if not url_value:
                continue

            job_listings.append(
                JobListing(
                    rank=idx,
                    company_name=res.get("source") or "Unknown",
                    company_size="Unknown",
                    company_stage="Unknown",
                    company_valuation="Unknown",
                    company_hq="Unknown",
                    company_founded="Unknown",
                    job_title=title,
                    job_id=None,
                    department="Unknown",
                    location="Unknown",
                    work_mode="Unknown",
                    salary_range="Unknown",
                    apply_link=url_value,
                    career_page=url_value,
                    posted_date=res.get("published_date", "Unknown"),
                    open_vacancies=None,
                    match_score=0.0,
                    hiring_probability=0.0,
                    overall_rank=0.0,
                    skills_matched=[],
                    skills_gap=[],
                    why_fit=description,
                    interview_process="Unknown",
                    interview_rounds=0,
                    avg_interview_days=0,
                    application_tip="Unknown",
                    resume_keywords=[],
                    culture_note="Unknown",
                    benefits=None,
                    urgency="Unknown",
                    deadline="Unknown",
                )
            )

        return job_listings

    def search_job_listings(self, query: str, count: int = 10) -> List[JobListing]:
        return self.results_to_job_listings(self.search(query=query, count=count))

    def search_job_listings_for_profile(self, profile: CandidateProfile) -> List[JobListing]:
        return self.results_to_job_listings(self.search_jobs_for_profile(profile=profile))

    def _mock_results(self, query: str, count: int) -> List[Dict[str, Any]]:
        base: List[Dict[str, Any]] = [
            {
                "title": "Software Engineer (Python)",
                "url": "https://example.com/jobs/python-engineer",
                "content": f"Mock result for query: {query}",
            },
            {
                "title": "Backend Developer - APIs",
                "url": "https://example.com/jobs/backend-apis",
                "content": f"Mock result for query: {query}",
            },
        ]
        return base[: max(1, min(count, len(base)))]


class TavilyJobSearcher:
    """Compatibility wrapper used by JobMatchingAgent."""

    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or os.getenv("TAVILY_API_KEY")
        self.searcher = TavilySearcher()

    def search(self, query: str, count: int = 10) -> List[JobListing]:
        if not self.api_key or self.api_key == "your_tavily_api_key_here":
            return self._fallback_results(query=query, count=count)

        return self.searcher.search_job_listings(query=query, count=count)

    def _fallback_results(self, query: str, count: int) -> List[JobListing]:
        base = [
            JobListing(
                rank=1,
                company_name="ExampleCorp",
                company_size="Unknown",
                company_stage="Unknown",
                company_valuation="Unknown",
                company_hq="Unknown",
                company_founded="Unknown",
                job_title="Software Engineer (Python)",
                job_id=None,
                department="Engineering",
                location="Remote",
                work_mode="Remote",
                salary_range="Unknown",
                apply_link="https://example.com/jobs/python-engineer",
                career_page="https://example.com/careers",
                posted_date="Unknown",
                open_vacancies=None,
                match_score=0.0,
                hiring_probability=0.0,
                overall_rank=0.0,
                skills_matched=[],
                skills_gap=[],
                why_fit=f"Mock result for query: {query}",
                interview_process="Unknown",
                interview_rounds=0,
                avg_interview_days=0,
                application_tip="Unknown",
                resume_keywords=[],
                culture_note="Unknown",
                benefits=None,
                urgency="Unknown",
                deadline="Unknown",
            ),
            JobListing(
                rank=2,
                company_name="Sample Inc",
                company_size="Unknown",
                company_stage="Unknown",
                company_valuation="Unknown",
                company_hq="Unknown",
                company_founded="Unknown",
                job_title="Backend Developer - APIs",
                job_id=None,
                department="Engineering",
                location="Bengaluru",
                work_mode="Hybrid",
                salary_range="Unknown",
                apply_link="https://example.com/jobs/backend-apis",
                career_page="https://example.com/careers",
                posted_date="Unknown",
                open_vacancies=None,
                match_score=0.0,
                hiring_probability=0.0,
                overall_rank=0.0,
                skills_matched=[],
                skills_gap=[],
                why_fit=f"Mock result for query: {query}",
                interview_process="Unknown",
                interview_rounds=0,
                avg_interview_days=0,
                application_tip="Unknown",
                resume_keywords=[],
                culture_note="Unknown",
                benefits=None,
                urgency="Unknown",
                deadline="Unknown",
            ),
        ]
        return base[: max(1, min(count, len(base)))]
