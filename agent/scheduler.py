from __future__ import annotations

import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.schedulers.base import STATE_RUNNING
from jinja2 import Environment, FileSystemLoader, select_autoescape
from sendgrid import SendGridAPIClient
from sendgrid.helpers.mail import Mail

from agent.core import JobMatchingAgent
from models.schemas import AgentResult, CandidateProfile, JobListing
from utils.storage import ResultStorage

logger = logging.getLogger(__name__)


class AgentScheduler:
    """Schedules recurring agent runs and dispatches email alerts when new jobs appear."""

    def __init__(self, agent: JobMatchingAgent, storage: ResultStorage, config) -> None:
        self.agent = agent
        self.storage = storage
        self.config = config

        self.scheduler = BackgroundScheduler()
        self.schedules_file = Path("data/schedules.json")
        self.schedules_file.parent.mkdir(parents=True, exist_ok=True)

        template_dir = (Path(__file__).resolve().parent / ".." / "templates").resolve()
        template_dir.mkdir(parents=True, exist_ok=True)
        self.jinja_env = Environment(
            loader=FileSystemLoader(str(template_dir)),
            autoescape=select_autoescape(["html", "xml"]),
        )

        # Ensure persisted schedules are enqueued when the scheduler starts.
        self.start()

    # ------------------------------------------------------------------
    # Persistence helpers
    # ------------------------------------------------------------------
    def _load_schedules(self) -> List[dict]:
        if self.schedules_file.exists():
            try:
                return json.loads(self.schedules_file.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                logger.error("Failed to load schedules file: %s", exc)
        return []

    def _save_schedules(self, schedules: List[dict]) -> None:
        self.schedules_file.write_text(json.dumps(schedules, indent=4), encoding="utf-8")

    def list_schedules(self) -> List[dict]:
        return self._load_schedules()

    # ------------------------------------------------------------------
    # Scheduling operations
    # ------------------------------------------------------------------
    def schedule_profile(self, profile_path: str, frequency: str, email: str) -> str:
        schedule_id = f"job_{len(self._load_schedules()) + 1}"
        schedules = self._load_schedules()
        schedules.append(
            {
                "id": schedule_id,
                "profile_path": profile_path,
                "frequency": frequency,
                "email": email,
            }
        )
        self._save_schedules(schedules)
        self._add_to_scheduler(schedule_id, profile_path, frequency, email)
        return schedule_id

    def remove_schedule(self, schedule_id: str) -> bool:
        schedules = self._load_schedules()
        updated = [sched for sched in schedules if sched.get("id") != schedule_id]
        if len(updated) == len(schedules):
            return False
        self._save_schedules(updated)
        try:
            self.scheduler.remove_job(schedule_id)
        except Exception:
            pass
        return True

    def _add_to_scheduler(self, schedule_id: str, profile_path: str, frequency: str, email: str) -> None:
        trigger_args = {}
        if frequency == "daily":
            trigger_args = {"trigger": "interval", "days": 1}
        elif frequency == "weekly":
            trigger_args = {"trigger": "interval", "weeks": 1}
        elif frequency == "monthly":
            trigger_args = {"trigger": "interval", "weeks": 4}

        if not trigger_args:
            logger.warning("Unsupported frequency '%s'; skipping schedule", frequency)
            return

        if self.scheduler.get_job(schedule_id):
            self.scheduler.remove_job(schedule_id)

        self.scheduler.add_job(
            self.run_scheduled_job,
            id=schedule_id,
            args=[profile_path, email],
            replace_existing=True,
            **trigger_args,
        )

    # ------------------------------------------------------------------
    # Execution & notifications
    # ------------------------------------------------------------------
    def run_scheduled_job(self, profile_path: str, email: str) -> None:
        logger.info("Running scheduled job for profile '%s'", profile_path)
        try:
            profile = CandidateProfile.from_json_file(profile_path)
            result = self.agent.run(profile)
            new_jobs = self.storage.get_new_jobs_since_last_run(result)
            run_id = self.storage.save_result(result)

            high_match_jobs = [job for job in new_jobs if job.match_score > 75]
            if high_match_jobs:
                self.send_job_alert_email(email, profile, high_match_jobs, result, run_id)
        except Exception as exc:
            logger.error("Scheduled job failed for '%s': %s", profile_path, exc)

    def send_job_alert_email(
        self,
        to_email: str,
        profile: CandidateProfile,
        new_jobs: List[JobListing],
        result: AgentResult,
        run_id: Optional[int] = None,
    ) -> bool:
        subject = f"{len(new_jobs)} new high-match jobs for {profile.full_name}"

        try:
            template = self.jinja_env.get_template("job_alert_email.html")
            html_content = template.render(
                name=profile.full_name,
                jobs=new_jobs,
                demand=result.market_demand,
                run_id=run_id,
                generated=datetime.now().isoformat(timespec="seconds"),
            )
        except Exception as exc:
            logger.warning("Falling back to plain email body: %s", exc)
            html_content = f"<h2>Found {len(new_jobs)} jobs!</h2>"

        sendgrid_key = os.getenv("SENDGRID_API_KEY")
        if sendgrid_key:
            try:
                message = Mail(
                    from_email="alerts@jobagent.local",
                    to_emails=to_email,
                    subject=subject,
                    html_content=html_content,
                )
                sg = SendGridAPIClient(sendgrid_key)
                sg.send(message)
                return True
            except Exception as exc:
                logger.error("SendGrid dispatch failed: %s", exc)

        # Fallback: save the email locally for manual review
        outputs_dir = Path("outputs/emails")
        outputs_dir.mkdir(parents=True, exist_ok=True)
        fallback_path = outputs_dir / f"{datetime.now().strftime('%Y%m%d%H%M%S')}_alert.html"
        fallback_path.write_text(html_content, encoding="utf-8")
        logger.info("Saved alert email to %s", fallback_path)
        return False

    # ------------------------------------------------------------------
    # Lifecycle management
    # ------------------------------------------------------------------
    def start(self) -> None:
        if self.scheduler.state != STATE_RUNNING:
            self.scheduler.start()
        for schedule in self._load_schedules():
            self._add_to_scheduler(
                schedule.get("id"),
                schedule.get("profile_path"),
                schedule.get("frequency"),
                schedule.get("email"),
            )

    def stop(self) -> None:
        if self.scheduler.running:
            self.scheduler.shutdown()
