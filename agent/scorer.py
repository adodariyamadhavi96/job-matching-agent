from __future__ import annotations

import re
from typing import Any, Dict, List

from models.schemas import CandidateProfile, JobListing


class JobScorer:
    """Algorithmic scoring engine to compute detailed match analysis."""

    def score_jobs(self, profile: CandidateProfile, jobs: List[JobListing]) -> List[JobListing]:
        """Mutates and returns jobs with computed scores and ranks."""
        known_skills = self._collect_profile_skills(profile)

        for job in jobs:
            jd_text = " ".join(
                filter(
                    None,
                    [
                        job.job_title,
                        job.why_fit,
                        job.resume_keywords and " ".join(job.resume_keywords),
                    ],
                )
            )
            extracted = self.extract_required_skills_from_jd(jd_text, known_skills)
            lower_known = {skill.lower() for skill in known_skills}

            job.skills_matched = sorted(
                {skill for skill in extracted if skill.lower() in lower_known}
            )
            job.skills_gap = sorted(
                {skill for skill in extracted if skill.lower() not in lower_known}
            )

            match_score = self.compute_match_score(profile, job)
            job.match_score = round(match_score, 2)

            hiring_probability = self.compute_hiring_probability(
                profile, job, job.match_score
            )
            job.hiring_probability = round(hiring_probability, 2)

        return self.rank_jobs(jobs)

    @staticmethod
    def _collect_profile_skills(profile: CandidateProfile) -> List[str]:
        skills: List[str] = []
        skills.extend(profile.core_skills)
        skills.extend(profile.programming_languages)
        skills.extend(profile.frameworks_tools)
        return [skill for skill in skills if skill]

    @staticmethod
    def compute_match_score(profile: CandidateProfile, job: JobListing) -> float:
        """Computes a weighted match score (0-100)."""
        score = 0.0

        total_required_skills = len(job.skills_matched) + len(job.skills_gap)
        if total_required_skills > 0:
            skills_ratio = len(job.skills_matched) / total_required_skills
            score += skills_ratio * 40.0
        else:
            score += 40.0

        levels = {
            "entry": 1,
            "junior": 2,
            "mid": 3,
            "mid-level": 3,
            "mid level": 3,
            "manager": 4,
            "senior": 4,
            "lead": 5,
            "principal": 5,
            "director": 6,
        }
        prof_level = levels.get(profile.seniority_level.lower(), 3)

        job_level = 3
        title_lower = job.job_title.lower()
        if any(token in title_lower for token in ("senior", "sr")):
            job_level = 4
        elif any(token in title_lower for token in ("lead", "principal")):
            job_level = 5
        elif "director" in title_lower:
            job_level = 6
        elif any(token in title_lower for token in ("junior", "jr")):
            job_level = 2
        elif any(token in title_lower for token in ("entry", "intern")):
            job_level = 1

        level_diff = abs(prof_level - job_level)
        if level_diff == 0:
            score += 25.0
        elif level_diff == 1:
            score += 15.0
        elif level_diff == 2:
            score += 5.0

        pref_mode = profile.work_mode_preference.lower()
        job_mode = job.work_mode.lower()
        if pref_mode == job_mode or pref_mode == "any":
            score += 15.0
        elif {
            pref_mode,
            job_mode,
        } <= {"remote", "hybrid"}:
            score += 8.0

        try:
            cleaned = job.salary_range.replace(",", "") if job.salary_range else ""
            numbers = [int(num) for num in re.findall(r"\d+", cleaned)]
            if numbers:
                job_min = min(numbers)
                job_max = max(numbers)
                if job_max < 1000:
                    job_min *= 1000
                    job_max *= 1000

                if job_max >= profile.expected_salary_min and job_min <= profile.expected_salary_max:
                    score += 10.0
                elif job_max >= profile.expected_salary_min * 0.8:
                    score += 5.0
            else:
                score += 5.0
        except Exception:  # pragma: no cover - defensive
            score += 5.0

        company_text = f"{job.company_name} {job.department}".lower()
        if any(ind.lower() in company_text for ind in profile.industry_preference):
            score += 10.0
        else:
            score += 5.0

        return min(max(score, 0.0), 100.0)

    @staticmethod
    def compute_hiring_probability(
        profile: CandidateProfile, job: JobListing, match_score: float
    ) -> float:
        """Returns a realistic probability (10-90)."""
        prob = match_score * 0.5

        try:
            size_digits = re.sub(r"\D", "", (job.company_size or "") + "0")
            size_value = int(size_digits or 0)
        except ValueError:
            size_value = 0

        stage = (job.company_stage or "").lower()
        if "startup" in stage or "seed" in stage or size_value < 500:
            prob += 10.0
        elif "mid" in stage or 500 <= size_value <= 10000:
            prob += 5.0
        else:
            prob -= 5.0

        gap_penalty = min(len(job.skills_gap) * 5.0, 20.0)
        prob -= gap_penalty

        notice = profile.notice_period_days
        if notice <= 0:
            prob += 5.0
        elif notice <= 30:
            prob += 0.0
        elif notice <= 60:
            prob -= 5.0
        else:
            prob -= 10.0

        cert_bonus = min(len(profile.certifications) * 3.0, 10.0)
        prob += cert_bonus

        return min(max(prob, 10.0), 90.0)

    @staticmethod
    def rank_jobs(jobs: List[JobListing]) -> List[JobListing]:
        for job in jobs:
            job.overall_rank = (job.match_score * 0.5) + (job.hiring_probability * 0.5)

        jobs.sort(key=lambda listing: listing.overall_rank, reverse=True)

        for idx, job in enumerate(jobs, start=1):
            job.rank = idx

        return jobs

    @staticmethod
    def generate_score_breakdown(
        profile: CandidateProfile, job: JobListing
    ) -> Dict[str, Any]:
        total_required = len(job.skills_matched) + len(job.skills_gap)
        skills_score = (
            len(job.skills_matched) / total_required * 40.0
            if total_required > 0
            else 40.0
        )

        return {
            "skills_score": round(skills_score, 1),
            "skills_detail": f"{len(job.skills_matched)}/{total_required or 1} required skills matched",
            "experience_score": 25.0
            if profile.seniority_level.lower() in job.job_title.lower()
            else 15.0,
            "experience_detail": "Candidate level versus job title seniority.",
            "location_score": 15.0
            if profile.work_mode_preference.lower() == job.work_mode.lower()
            else 8.0,
            "location_detail": f"Preference {profile.work_mode_preference} vs Job {job.work_mode}",
            "overall_match": round(job.match_score, 1),
            "probability_factors": f"{len(job.skills_gap)} skill gaps, {profile.notice_period_days}d notice period",
        }

    @staticmethod
    def extract_required_skills_from_jd(
        jd_text: str, known_skills: List[str]
    ) -> List[str]:
        found_skills: List[str] = []
        jd_lower = (jd_text or "").lower()

        for skill in known_skills:
            if not skill:
                continue
            pattern = r"\b" + re.escape(skill.lower()) + r"\b"
            if re.search(pattern, jd_lower):
                found_skills.append(skill)

        return found_skills
