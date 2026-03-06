from __future__ import annotations

import json
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

try:
    import google.generativeai as genai  # type: ignore
except ImportError:  # pragma: no cover - optional dependency during offline tests
    genai = None

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from agent.prompts import JOB_ANALYSIS_PROMPT_TEMPLATE, SYSTEM_PROMPT
from agent.scorer import JobScorer
from agent.searcher import TavilySearcher
from config import Config
from models.schemas import AgentResult, CandidateProfile


class JobMatchingAgent:
    """Core orchestrator for the Job Matching Agent pipeline."""

    def __init__(self, config=Config):
        self.config = config
        self.logger = logging.getLogger(__name__)

        self.searcher = TavilySearcher()
        self.scorer = JobScorer()
        self.last_output_path: Optional[Path] = None

        api_key = self.config.GEMINI_API_KEY
        self.llm_enabled = bool(
            api_key
            and api_key != "your_gemini_api_key_here"
            and genai is not None
        )

        if self.llm_enabled:
            genai.configure(api_key=api_key)
            self.model = genai.GenerativeModel(
                model_name="gemini-2.5-flash",
                system_instruction=SYSTEM_PROMPT,
            )
        else:
            self.model = None
            if genai is None:
                self.logger.warning(
                    "google-generativeai is not installed; running in offline fallback mode."
                )
            else:
                self.logger.warning(
                    "Gemini API key missing or placeholder; running in offline fallback mode."
                )

    def run(self, profile: CandidateProfile) -> AgentResult:
        """Runs the end-to-end agent workflow for a profile."""
        self.logger.info(
            "Agent run started for profile: %s at %s",
            profile.full_name,
            datetime.now().isoformat(),
        )

        if self.llm_enabled and self.model is not None:
            raw_results = self.searcher.search_jobs_for_profile(profile)
            formatted_results = self.searcher.format_results_for_llm(raw_results)

            prompt = JOB_ANALYSIS_PROMPT_TEMPLATE.format(
                candidate_profile_json=profile.model_dump_json(),
                search_results_text=formatted_results,
                current_date=datetime.now().strftime("%Y-%m-%d"),
            )

            response_text = self._call_llm(prompt)
            result = self._parse_response(response_text)
            result = self._compute_overall_ranks(result)
        else:
            result = self._fallback_agent_result(profile)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = Path("outputs") / f"result_{timestamp}.json"
        self.last_output_path = output_path
        result.to_json(str(output_path))
        self.logger.info("Successfully saved AgentResult to %s", output_path)
        return result

    def _call_llm(self, prompt: str) -> str:
        """Calls Google Gemini API with retries and token logging."""
        if not self.llm_enabled or self.model is None:
            raise RuntimeError("Gemini model is not initialized.")

        max_retries = 3
        for attempt in range(max_retries):
            try:
                response = self.model.generate_content(prompt)

                if getattr(response, "usage_metadata", None):
                    usage = response.usage_metadata
                    self.logger.info(
                        "Tokens - Prompt: %s, Candidates: %s, Total: %s",
                        usage.prompt_token_count,
                        usage.candidates_token_count,
                        usage.total_token_count,
                    )

                return response.text

            except Exception as err:  # pragma: no cover - network dependent
                self.logger.error(
                    "LLM API call failed on attempt %s/%s: %s",
                    attempt + 1,
                    max_retries,
                    err,
                )
                if attempt < max_retries - 1:
                    time.sleep(2)
                else:
                    raise RuntimeError(
                        f"Failed to get response from Gemini after {max_retries} attempts."
                    ) from err

        return ""

    def _parse_response(self, response_text: str) -> AgentResult:
        """Parses LLM JSON response into an AgentResult object."""
        clean_text = response_text.strip()

        if clean_text.startswith("```json"):
            clean_text = clean_text[7:]
        elif clean_text.startswith("```"):
            clean_text = clean_text[3:]

        if clean_text.endswith("```"):
            clean_text = clean_text[:-3]

        clean_text = clean_text.strip()

        try:
            data = json.loads(clean_text)
            return AgentResult.model_validate(data)
        except json.JSONDecodeError as err:
            self.logger.error("JSON parsing failed. Raw response:\n%s", response_text)
            raise ValueError(f"LLM returned invalid JSON: {err}") from err
        except Exception as err:  # pragma: no cover - schema dependent
            self.logger.error("Pydantic validation failed. Raw response:\n%s", response_text)
            raise ValueError("LLM response did not match AgentResult schema") from err

    def _compute_overall_ranks(self, result: AgentResult) -> AgentResult:
        """Recomputes overall ranks and sorts the job listings."""
        for job in result.jobs:
            job.overall_rank = (job.match_score * 0.5) + (job.hiring_probability * 0.5)

        result.jobs.sort(key=lambda j: j.overall_rank, reverse=True)

        for idx, job in enumerate(result.jobs, start=1):
            job.rank = idx

        return result

    def _fallback_agent_result(self, profile: CandidateProfile) -> AgentResult:
        """Builds an AgentResult when Gemini is unavailable."""
        job_listings = self.searcher.search_job_listings_for_profile(profile)
        scored_jobs = self.scorer.score_jobs(profile=profile, jobs=job_listings)[:15]

        strengths = [s for s in profile.core_skills if s]
        if not strengths:
            strengths = [s for s in profile.programming_languages if s]
        if not strengths:
            strengths = [profile.target_role or profile.current_role or "Professional"]

        gaps = [g for g in profile.frameworks_tools if g]
        if not gaps:
            gaps = ["Enable Gemini API to unlock deeper insights."]

        avg_salary = (
            f"{profile.expected_salary_min} - {profile.expected_salary_max} "
            f"{profile.salary_currency}"
        )

        result = AgentResult(
            timestamp=datetime.now(),
            candidate_name=profile.full_name,
            agent_summary="Offline summary generated without Gemini insights.",
            market_demand="Unknown (offline mode)",
            market_insight="Algorithmic scorer used; provide Gemini API key for richer analysis.",
            avg_salary_range=avg_salary,
            total_active_jobs=len(scored_jobs),
            searched_platforms=["Tavily Search (cache/mock)"],
            candidate_strengths=strengths[:5],
            candidate_gaps=gaps[:5],
            jobs=scored_jobs,
            top_strategies=[
                f"Target {profile.target_role} roles highlighting {strengths[0]}" if strengths else "Target aligned roles",
                "Prioritize companies open to remote or hybrid work.",
                "Prepare STAR stories for recent impact projects.",
            ],
            quick_wins=[
                f"Emphasize {strengths[0]} achievements in resume." if strengths else "Emphasize recent achievements in resume.",
                "Refresh LinkedIn profile with quantifiable outcomes.",
                "Reach out to 3 recruiters in the next week.",
            ],
            profile_score=7,
            profile_improvement_tips=[
                "Add quantified metrics to top projects.",
                "Expand portfolio or GitHub with recent work.",
                "Secure an additional certification aligned to target role.",
            ],
        )

        return self._compute_overall_ranks(result)

    def print_summary(self, result: AgentResult) -> None:
        """Prints a rich terminal summary of the AgentResult."""
        console = Console()

        strengths_text = ", ".join(result.candidate_strengths) if result.candidate_strengths else "-"
        strategies = result.top_strategies[:3]

        summary_panel = Panel(
            f"[bold cyan]Market Demand:[/bold cyan] {result.market_demand}\n"
            f"[bold cyan]Average Salary Range:[/bold cyan] {result.avg_salary_range}\n"
            f"[bold cyan]Total Active Jobs:[/bold cyan] {result.total_active_jobs}",
            title="Market Overview",
            expand=False,
        )
        console.print(summary_panel)
        console.print()

        console.print("[bold green]Candidate Strengths:[/bold green]")
        console.print(f"  {strengths_text}")
        console.print()

        console.print("[bold yellow]Top 3 Strategies:[/bold yellow]")
        if strategies:
            for idx, strategy in enumerate(strategies, start=1):
                console.print(f"  {idx}. {strategy}")
        else:
            console.print("  (No strategies provided)")
        console.print()

        table = Table(title="Top 5 Job Matches")
        table.add_column("Rank", justify="center", style="cyan", no_wrap=True)
        table.add_column("Company", style="magenta")
        table.add_column("Job Title", style="green")
        table.add_column("Match %", justify="right", style="yellow")
        table.add_column("Prob %", justify="right", style="blue")

        for job in result.top_jobs(5):
            table.add_row(
                str(job.rank),
                job.company_name,
                job.job_title,
                f"{job.match_score:.1f}%",
                f"{job.hiring_probability:.1f}%",
            )

        console.print(table)
