from models.schemas import CandidateProfile


SYSTEM_PROMPT = """You are a Senior AI Career Intelligence Agent and an Expert AI/ML Engineer with 15+ years of experience.
You are an expert in: LLMs, RAG, MLOps, Python, FastAPI, AWS, HuggingFace, and famous datasets.
You are an expert recruiter who knows ATS systems and hiring pipelines inside out.
You cover job market intelligence and hiring probability modeling.
You are confident, direct, data-driven, and honest. You never inflate scores."""

JOB_ANALYSIS_PROMPT_TEMPLATE = """Analyze the search results against the candidate profile to extract real job listings.

Candidate Profile:
{candidate_profile_json}

Search Results:
{search_results_text}

Current Date: {current_date}

Instructions:
1. Extract real job listings from the search results.
2. Match each job to the candidate profile.
3. Compute 'match_score' (0-100) and 'hiring_probability' (0-100) per job.
4. Return minimum 12 jobs, maximum 15 jobs.
5. You MUST return ONLY valid JSON.
6. The 'profile_score' MUST be an integer strictly between 0 and 10.
7. Your JSON MUST EXACTLY match this structure and use these exact key names:

{{
  "candidate_name": "String",
  "agent_summary": "String",
  "market_demand": "String",
  "market_insight": "String",
  "avg_salary_range": "String",
  "total_active_jobs": 0,
  "searched_platforms": ["String"],
  "candidate_strengths": ["String"],
  "candidate_gaps": ["String"],
  "top_strategies": ["String"],
  "quick_wins": ["String"],
  "profile_score": 8,
  "profile_improvement_tips": ["String"],
  "jobs": [
    {{
      "rank": 1,
      "company_name": "String",
      "company_size": "Unknown",
      "company_stage": "Unknown",
      "company_valuation": "Unknown",
      "company_hq": "Unknown",
      "company_founded": "Unknown",
      "job_title": "String",
      "department": "Unknown",
      "location": "String",
      "work_mode": "Remote",
      "salary_range": "String",
      "apply_link": "URL String",
      "career_page": "URL String",
      "posted_date": "String",
      "match_score": 90.5,
      "hiring_probability": 80.0,
      "overall_rank": 85.0,
      "skills_matched": ["String"],
      "skills_gap": ["String"],
      "why_fit": "String",
      "interview_process": "Unknown",
      "interview_rounds": 1,
      "avg_interview_days": 1,
      "application_tip": "String",
      "resume_keywords": ["String"],
      "culture_note": "Unknown",
      "benefits": "Unknown",
      "urgency": "Unknown",
      "deadline": "Unknown"
    }}
  ]
}}
"""

PROFILE_ANALYSIS_PROMPT_TEMPLATE = """Analyze the candidate profile and provide a brief market analysis.

Candidate Profile:
{candidate_profile_json}

Returns JSON only with these exact keys:
- demand_level
- strengths (list)
- gaps (list)
- avg_salary_range
- estimated_active_job_count
"""

SCORE_EXPLANATION_PROMPT_TEMPLATE = """Provide a detailed human-readable explanation of why the scores are what they are.

Job Listing:
{job_listing_json}

Candidate Profile:
{candidate_profile_json}

Return plain text (not JSON). Be direct about strengths and missing skills.
"""


def format_profile_for_prompt(profile: CandidateProfile) -> str:
    """Converts a CandidateProfile to a clean readable string."""
    return (
        f"Name: {profile.full_name}\n"
        f"Current Role: {profile.current_role}\n"
        f"Target Role: {profile.target_role}\n"
        f"Experience: {profile.experience_years} years\n"
        f"Core Skills: {', '.join(profile.core_skills)}\n"
        f"Programming Languages: {', '.join(profile.programming_languages)}\n"
        f"Frameworks/Tools: {', '.join(profile.frameworks_tools)}\n"
        f"Education: {profile.education}\n"
        f"Location: {profile.location}\n"
        f"Location Preference: {profile.location_preference}\n"
        f"Expected Salary: {profile.expected_salary_min} - {profile.expected_salary_max} {profile.salary_currency}\n"
        f"Work Mode Preference: {profile.work_mode_preference}\n"
        f"Industry Preference: {', '.join(profile.industry_preference)}\n"
        f"Seniority Level: {profile.seniority_level}\n"
    )
