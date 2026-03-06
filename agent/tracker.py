import logging
import sqlite3
from datetime import date, datetime
from typing import Dict, List

from models.schemas import JobListing

logger = logging.getLogger(__name__)


class ApplicationTracker:
    """Manages persisted job applications for the drag-and-drop tracker."""

    def __init__(self, db_path: str = "data/agent_results.db") -> None:
        self.db_path = db_path
        self._initialize_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _initialize_db(self) -> None:
        with self._get_connection() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS applications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT,
                    company TEXT NOT NULL,
                    job_title TEXT NOT NULL,
                    apply_link TEXT,
                    applied_date TEXT,
                    status TEXT NOT NULL,
                    notes TEXT,
                    next_action_date TEXT,
                    next_action_description TEXT,
                    run_id INTEGER,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def save_job(self, job: JobListing, run_id: int) -> int:
        now = datetime.now().isoformat()
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO applications (
                    job_id, company, job_title, apply_link, status, run_id, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job.job_id,
                    job.company_name,
                    job.job_title,
                    job.apply_link,
                    "saved",
                    run_id,
                    now,
                    now,
                ),
            )
            conn.commit()
            return cursor.lastrowid

    def mark_applied(self, application_id: int, notes: str = "") -> bool:
        return self.update_status(application_id, "applied", notes)

    def update_status(
        self,
        application_id: int,
        status: str,
        notes: str = "",
        next_action_date: date | None = None,
        next_action_desc: str | None = None,
    ) -> bool:
        now = datetime.now().isoformat()
        action_date_str = next_action_date.isoformat() if next_action_date else None

        with self._get_connection() as conn:
            conn.execute(
                """
                UPDATE applications
                SET status = ?, notes = ?, next_action_date = ?, next_action_description = ?, updated_at = ?
                WHERE id = ?
                """,
                (status, notes, action_date_str, next_action_desc, now, application_id),
            )
            conn.commit()
            return True

    def get_pipeline(self) -> Dict[str, List[dict]]:
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT * FROM applications")
            rows = [dict(row) for row in cursor.fetchall()]

        pipeline = {
            "saved": [],
            "applied": [],
            "screening": [],
            "interview": [],
            "final_round": [],
            "offer": [],
            "rejected": [],
            "withdrawn": [],
        }
        for row in rows:
            status = row.get("status", "saved")
            pipeline.setdefault(status, []).append(row)
        return pipeline

    def get_upcoming_actions(self, days_ahead: int = 7) -> List[dict]:
        today = date.today().isoformat()
        with self._get_connection() as conn:
            cursor = conn.execute(
                """
                SELECT * FROM applications
                WHERE next_action_date IS NOT NULL AND next_action_date >= ?
                ORDER BY next_action_date ASC
                LIMIT 50
                """,
                (today,),
            )
            return [dict(row) for row in cursor.fetchall()]

    def get_stats(self) -> dict:
        pipeline = self.get_pipeline()
        total_applied = (
            len(pipeline.get("applied", []))
            + len(pipeline.get("screening", []))
            + len(pipeline.get("interview", []))
            + len(pipeline.get("final_round", []))
            + len(pipeline.get("offer", []))
            + len(pipeline.get("rejected", []))
        )
        total_interviews = (
            len(pipeline.get("interview", []))
            + len(pipeline.get("final_round", []))
            + len(pipeline.get("offer", []))
        )
        offer_rate = (
            len(pipeline.get("offer", [])) / total_applied * 100 if total_applied else 0
        )

        return {
            "total_applied": total_applied,
            "total_interviews": total_interviews,
            "offer_rate": round(offer_rate, 2),
            "applications_this_week": len(pipeline.get("applied", [])),
        }
