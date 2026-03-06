from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List

try:
    import fitz  # type: ignore
except ImportError:  # pragma: no cover - optional dependency during tests
    fitz = None

try:
    import google.generativeai as genai  # type: ignore
except ImportError:  # pragma: no cover - optional dependency during offline mode
    genai = None

from config import Config
from models.schemas import CandidateProfile, JobListing

logger = logging.getLogger(__name__)


class ResumeParser:
    """Extracts text from PDF resumes and maps them to structured CandidateProfiles."""

    def __init__(self, config=Config):
        self.config = config
        api_key = getattr(self.config, "GEMINI_API_KEY", None)
        self.llm_enabled = bool(
            api_key
            and api_key != "your_gemini_api_key_here"
            and genai is not None
        )

        if self.llm_enabled:
            genai.configure(api_key=api_key)
            self.model = genai.GenerativeModel("gemini-2.5-flash")
        else:
            self.model = None
            if genai is None:
                logger.warning(
                    "google-generativeai is not installed; resume parsing will run in offline mode."
                )
            else:
                logger.warning(
                    "Gemini API key missing or placeholder; resume parsing will run in offline mode."
                )

    def extract_text(self, pdf_path: str) -> str:
        """Extracts plain text from a PDF file using PyMuPDF."""
        if fitz is None:
            raise RuntimeError(
                "PyMuPDF (fitz) is required for resume parsing. Install it via 'pip install PyMuPDF'."
            )

        pdf_file = Path(pdf_path)
        if not pdf_file.exists():
            raise FileNotFoundError(f"PDF resume not found at: {pdf_path}")

        document = None
        try:
            document = fitz.open(pdf_path)
            text_content = "".join(page.get_text() for page in document)
        except Exception as exc:  # pragma: no cover - depends on external file
            logger.error("Failed to extract text from PDF '%s': %s", pdf_path, exc)
            raise
        finally:
            try:
                if document is not None:
                    document.close()
            except Exception:  # pragma: no cover - best effort cleanup
                pass

        clean_text = " ".join(text_content.split())
        if not clean_text:
            raise ValueError("PDF appears to contain no extractable text.")
        return clean_text

    def parse_resume(self, pdf_path: str) -> CandidateProfile:
        """Extracts text and maps it to the CandidateProfile schema via Gemini."""
        resume_text = self.extract_text(pdf_path)

        if not self.llm_enabled or self.model is None:
            raise RuntimeError(
                "Resume parsing requires Gemini API access. Configure GEMINI_API_KEY to enable it."
            )

        prompt = f"""
        Extract the candidate's profile from the following resume text and format it STRICTLY
        as a JSON object matching this Pydantic schema structure.
        If a field is missing from the resume, use reasonable defaults
        (like 0 for salary, [] for lists, or "Unknown" for text).
        Do not include markdown fences, just output raw JSON.

        Schema requirements:
        - full_name (str)
        - current_role (str)
        - target_role (str)
        - experience_years (float)
        - core_skills (List[str])
        - programming_languages (List[str])
        - frameworks_tools (List[str])
        - education (str)
        - certifications (List[str])
        - location (str)
        - location_preference (str)
        - expected_salary_min (int)
        - expected_salary_max (int)
        - salary_currency (str - default "INR")
        - work_mode_preference (str)
        - industry_preference (List[str])
        - seniority_level (str)
        - notice_period_days (int)
        - key_achievements (List[str])
        - portfolio_url (str, optional)

        Resume Text:
        {resume_text}
        """

        try:
            response = self.model.generate_content(prompt)
            clean_json = response.text.replace("```json", "").replace("```", "").strip()
            data = json.loads(clean_json)
            return CandidateProfile.model_validate(data)
        except Exception as exc:  # pragma: no cover - network/schema dependent
            logger.error("Failed to parse resume via Gemini: %s", exc)
            raise ValueError(f"LLM extraction failed: {exc}") from exc

    def generate_gap_analysis(
        self, profile: CandidateProfile, jobs: List[JobListing]
    ) -> Dict[str, Any]:
        """Compares the candidate skills against job requirements to surface gaps."""
        aggregated_skills: Dict[str, int] = {}
        for job in jobs[:5]:
            for skill in job.skills_matched + job.skills_gap:
                if not skill:
                    continue
                aggregated_skills[skill] = aggregated_skills.get(skill, 0) + 1

        portfolio_skills = {
            skill.lower()
            for skill in (
                profile.core_skills
                + profile.programming_languages
                + profile.frameworks_tools
            )
        }

        missing_skills: List[str] = [
            skill
            for skill, _ in sorted(
                aggregated_skills.items(), key=lambda item: item[1], reverse=True
            )
            if skill.lower() not in portfolio_skills
        ]

        recommended_learning = missing_skills[:3]
        recommended_certs: List[str] = []
        if missing_skills:
            recommended_certs.append(f"Certification in {missing_skills[0]}")

        tips: List[str] = []
        if missing_skills:
            tips.append(
                f"Ensure {missing_skills[0]} is mentioned explicitly if you possess relevant experience."
            )
            tips.append("Mirror critical keywords from target job descriptions in your resume.")

        return {
            "missing_skills": missing_skills[:5],
            "recommended_learning": recommended_learning,
            "recommended_certs": recommended_certs or ["Cloud Certification"],
            "ats_optimization_tips": tips,
            "overall_resume_score": max(5, 10 - len(missing_skills[:5])),
        }

    def generate_ats_optimized_summary(
        self, profile: CandidateProfile, target_job: JobListing
    ) -> str:
        """Produces a concise ATS-optimized summary for the candidate."""
        if not self.llm_enabled or self.model is None:
            raise RuntimeError(
                "ATS summary generation requires Gemini API access. Configure GEMINI_API_KEY to enable it."
            )

        keywords: List[str] = []
        if target_job.resume_keywords:
            keywords = target_job.resume_keywords
        elif target_job.skills_matched:
            keywords = target_job.skills_matched[:3]

        prompt = f"""
        Write a 3-4 sentence professional resume summary for {profile.full_name}.
        They are a {profile.current_role} targeting a {target_job.job_title} role at {target_job.company_name}.
        Incorporate these ATS keywords seamlessly: {', '.join(keywords)}.
        Tone: Professional, confident, action-oriented.
        Return ONLY the summary text.
        """

        response = self.model.generate_content(prompt)
        return response.text.strip()
