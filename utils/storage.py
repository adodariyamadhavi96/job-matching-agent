import json
import sqlite3
import logging
from pathlib import Path
from typing import List, Dict, Optional

from models.schemas import AgentResult, JobListing

logger = logging.getLogger(__name__)


class ResultStorage:
    """Handles saving, loading, and querying past agent results using SQLite."""

    def __init__(self, db_path: str = "data/agent_results.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize_db()

    def _get_connection(self) -> sqlite3.Connection:
        """Returns a configured SQLite connection."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _initialize_db(self) -> None:
        """Creates the necessary database tables if they do not exist."""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS runs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        timestamp TEXT NOT NULL,
                        candidate_name TEXT NOT NULL,
                        market_demand TEXT,
                        profile_score INTEGER,
                        total_jobs_found INTEGER,
                        json_blob TEXT NOT NULL
                    )
                    """
                )

                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS jobs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        run_id INTEGER NOT NULL,
                        company TEXT NOT NULL,
                        job_title TEXT NOT NULL,
                        match_score REAL NOT NULL,
                        hiring_probability REAL NOT NULL,
                        overall_rank REAL NOT NULL,
                        apply_link TEXT,
                        FOREIGN KEY (run_id) REFERENCES runs (id) ON DELETE CASCADE
                    )
                    """
                )

                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS searches (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        run_id INTEGER NOT NULL,
                        query TEXT NOT NULL,
                        platform TEXT NOT NULL,
                        results_count INTEGER NOT NULL,
                        FOREIGN KEY (run_id) REFERENCES runs (id) ON DELETE CASCADE
                    )
                    """
                )
                conn.commit()
        except sqlite3.Error as error:
            logger.error("Database initialization error: %s", error)
            raise

    def save_result(self, result: AgentResult) -> int:
        """Saves the full result and associated jobs."""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                cursor.execute(
                    """
                    INSERT INTO runs (
                        timestamp, candidate_name, market_demand,
                        profile_score, total_jobs_found, json_blob
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        result.timestamp.isoformat(),
                        result.candidate_name,
                        result.market_demand,
                        result.profile_score,
                        result.total_active_jobs,
                        result.model_dump_json(),
                    ),
                )

                run_id = cursor.lastrowid

                for job in result.jobs:
                    cursor.execute(
                        """
                        INSERT INTO jobs (
                            run_id, company, job_title, match_score,
                            hiring_probability, overall_rank, apply_link
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            run_id,
                            job.company_name,
                            job.job_title,
                            job.match_score,
                            job.hiring_probability,
                            job.overall_rank,
                            job.apply_link,
                        ),
                    )

                conn.commit()
                return run_id
        except sqlite3.Error as error:
            logger.error("Error saving result to database: %s", error)
            raise

    def load_result(self, run_id: int) -> Optional[AgentResult]:
        """Loads a specific run by ID."""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT json_blob FROM runs WHERE id = ?", (run_id,))
                row = cursor.fetchone()

                if row:
                    data = json.loads(row["json_blob"])
                    return AgentResult.model_validate(data)
                return None
        except sqlite3.Error as error:
            logger.error("Error loading result %s: %s", run_id, error)
            raise

    def list_runs(self, limit: int = 20) -> List[Dict]:
        """Returns a list of recent runs with summary metrics."""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT
                        r.id, r.timestamp, r.candidate_name, r.market_demand,
                        (
                            SELECT company FROM jobs j
                            WHERE j.run_id = r.id
                            ORDER BY match_score DESC
                            LIMIT 1
                        ) AS top_company,
                        (
                            SELECT match_score FROM jobs j
                            WHERE j.run_id = r.id
                            ORDER BY match_score DESC
                            LIMIT 1
                        ) AS top_match_score
                    FROM runs r
                    ORDER BY r.timestamp DESC
                    LIMIT ?
                    """,
                    (limit,),
                )

                return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as error:
            logger.error("Error listing runs: %s", error)
            return []

    def get_top_jobs_ever(self, n: int = 10) -> List[Dict]:
        """Queries top jobs by match score across all runs."""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT
                        j.company, j.job_title, j.match_score, j.hiring_probability,
                        j.apply_link, r.timestamp AS run_timestamp
                    FROM jobs j
                    JOIN runs r ON j.run_id = r.id
                    ORDER BY j.match_score DESC, j.overall_rank DESC
                    LIMIT ?
                    """,
                    (n,),
                )

                return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as error:
            logger.error("Error fetching top jobs: %s", error)
            return []

    def get_new_jobs_since_last_run(self, current_result: AgentResult) -> List[JobListing]:
        """Returns new jobs compared to the last run for this candidate."""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT id FROM runs
                    WHERE candidate_name = ?
                    ORDER BY timestamp DESC
                    LIMIT 1
                    """,
                    (current_result.candidate_name,),
                )

                row = cursor.fetchone()
                if not row:
                    return current_result.jobs

                last_run_id = row["id"]

                cursor.execute(
                    """
                    SELECT company, job_title
                    FROM jobs
                    WHERE run_id = ?
                    """,
                    (last_run_id,),
                )

                past_jobs = {
                    (rec["company"].lower(), rec["job_title"].lower())
                    for rec in cursor.fetchall()
                }

                new_jobs: List[JobListing] = []
                for job in current_result.jobs:
                    job_key = (job.company_name.lower(), job.job_title.lower())
                    if job_key not in past_jobs:
                        new_jobs.append(job)

                return new_jobs
        except sqlite3.Error as error:
            logger.error("Error computing new jobs: %s", error)
            return current_result.jobs

    def cleanup_old_runs(self, keep_last_n: int = 30) -> int:
        """Deletes runs older than the specified retention threshold."""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    DELETE FROM runs
                    WHERE id NOT IN (
                        SELECT id FROM runs
                        ORDER BY timestamp DESC
                        LIMIT ?
                    )
                    """,
                    (keep_last_n,),
                )

                deleted_count = cursor.rowcount
                conn.commit()
                return deleted_count
        except sqlite3.Error as error:
            logger.error("Error cleaning up old runs: %s", error)
            return 0


if __name__ == "__main__":
    from datetime import datetime

    print("Testing ResultStorage module...")
    storage = ResultStorage("data/test_agent_results.db")

    mock_job = JobListing(
        rank=1,
        company_name="OpenAI",
        company_size="1000",
        company_stage="Growth",
        company_valuation="$80B",
        company_hq="SF",
        company_founded="2015",
        job_title="AI Researcher",
        department="Research",
        location="SF",
        work_mode="Hybrid",
        salary_range="300k-500k",
        apply_link="http://openai.com/careers",
        career_page="http://openai.com/careers",
        posted_date="Today",
        match_score=95.0,
        hiring_probability=85.0,
        overall_rank=90.0,
        skills_matched=["Python", "Transformers"],
        skills_gap=[],
        why_fit="Good fit",
        interview_process="Standard",
        interview_rounds=4,
        avg_interview_days=20,
        application_tip="Apply fast",
        resume_keywords=[],
        culture_note="Intense",
        benefits=None,
        urgency="High",
        deadline="Soon",
    )

    mock_result = AgentResult(
        timestamp=datetime.now(),
        candidate_name="Alex Test",
        agent_summary="Great profile",
        market_demand="High",
        market_insight="Lots of jobs",
        avg_salary_range="200k-400k",
        total_active_jobs=100,
        searched_platforms=["Test Platform"],
        candidate_strengths=["Python"],
        candidate_gaps=["Vision"],
        jobs=[mock_job],
        top_strategies=["Strategy"],
        quick_wins=["Win"],
        profile_score=9,
        profile_improvement_tips=["Tip"],
    )

    run_id = storage.save_result(mock_result)
    print(f"1. Saved run with ID: {run_id}")

    loaded = storage.load_result(run_id)
    print(f"2. Loaded run candidate: {loaded.candidate_name if loaded else 'FAILED'}")

    runs = storage.list_runs()
    print(f"3. Listed runs count: {len(runs)}")
    if runs:
        print(f"   Top run company: {runs[0].get('top_company')}")

    top_jobs = storage.get_top_jobs_ever(1)
    print(
        "4. Top job company across all runs:"
        f" {top_jobs[0].get('company') if top_jobs else 'None'}"
    )

    deleted = storage.cleanup_old_runs(keep_last_n=10)
    print(f"5. Cleanup deleted {deleted} old runs.")

    print("ResultStorage tests completed successfully.")
