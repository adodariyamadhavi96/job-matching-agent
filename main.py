from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table


console = Console()


def validate_environment():
    """Validates env vars before doing anything else."""
    try:
        from config import Config

        Config.validate(require_keys=False)

        if not Config.GEMINI_API_KEY or Config.GEMINI_API_KEY == "your_gemini_api_key_here":
            console.print(
                "[yellow]Gemini API key not set. Running in offline fallback mode.[/yellow]"
            )
        if not Config.TAVILY_API_KEY or Config.TAVILY_API_KEY == "your_tavily_api_key_here":
            console.print(
                "[yellow]Tavily API key not set. Using cached or mock search results.[/yellow]"
            )

        return Config

    except ValueError as error:
        console.print(f"[bold red]Configuration Error:[/bold red] {error}")
        console.print(
            "[yellow]Set GEMINI_API_KEY via https://aistudio.google.com and TAVILY_API_KEY via https://app.tavily.com/home[/yellow]"
        )
        sys.exit(1)
    except Exception as error:  # pragma: no cover - defensive
        console.print(f"[bold red]Unexpected startup error:[/bold red] {error}")
        sys.exit(1)


def run_agent_with_spinner(profile, config):
    """Wraps the agent execution in a visual loading spinner."""
    from agent.core import JobMatchingAgent

    agent = JobMatchingAgent(config)

    console.print(
        f"[bold cyan]Agent starting...[/bold cyan] searching job platforms for matches with {profile.full_name}."
    )

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        transient=True,
    ) as progress:
        progress.add_task(
            description="[green]Scraping jobs, analyzing requirements, and scoring matches...[/green]",
            total=None,
        )

        try:
            result = agent.run(profile)
            return result, agent
        except Exception as error:  # pragma: no cover - defensive
            console.print(f"[bold red]Error during agent execution:[/bold red] {error}")
            sys.exit(1)


def handle_run(args, config):
    from models.schemas import CandidateProfile

    try:
        profile = CandidateProfile.from_json_file(args.profile)
    except FileNotFoundError:
        console.print(f"[bold red]Error:[/bold red] Profile file not found at '{args.profile}'")
        sys.exit(1)
    except Exception as error:
        console.print(f"[bold red]Error parsing profile JSON:[/bold red] {error}")
        sys.exit(1)

    result, agent = run_agent_with_spinner(profile, config)
    agent.print_summary(result)

    if not args.save:
        console.print(
            "[yellow]Note: Results are auto-saved by the agent in the outputs/ directory.[/yellow]"
        )


def handle_demo(args, config):
    from models.schemas import CandidateProfile

    demo_profile = CandidateProfile(
        full_name="Alex Kumar",
        current_role="AI/ML Engineer",
        target_role="Senior AI Engineer",
        experience_years=4.0,
        core_skills=[
            "Python",
            "LLMs",
            "RAG",
            "LangChain",
            "HuggingFace",
            "FastAPI",
            "AWS",
        ],
        programming_languages=["Python", "JavaScript", "SQL"],
        frameworks_tools=["LangChain", "FastAPI", "Docker", "PyTorch"],
        education="B.Tech in Computer Science",
        certifications=["AWS Certified Solutions Architect"],
        location="Bengaluru, India",
        location_preference="Bengaluru or Remote",
        expected_salary_min=2_000_000,
        expected_salary_max=3_500_000,
        salary_currency="INR",
        work_mode_preference="Hybrid",
        industry_preference=["Tech", "Startups"],
        seniority_level="Senior",
        notice_period_days=30,
        key_achievements=[
            "Built and deployed a RAG-based internal knowledge bot reducing support tickets by 30%.",
            "Optimized LLM inference pipeline, cutting latency by 200ms.",
        ],
    )

    console.print(
        "[bold yellow]Running Demo Mode for profile: Alex Kumar[/bold yellow]\n"
    )
    result, agent = run_agent_with_spinner(demo_profile, config)
    agent.print_summary(result)


def handle_list(args, config):  # pylint: disable=unused-argument
    outputs_dir = Path("outputs")
    if not outputs_dir.exists() or not outputs_dir.is_dir():
        console.print(
            "[yellow]No outputs folder found. Run the agent first to generate results.[/yellow]"
        )
        return

    json_files = list(outputs_dir.glob("*.json"))
    if not json_files:
        console.print("[yellow]No saved results found in the outputs directory.[/yellow]")
        return

    table = Table(title="Saved Agent Results")
    table.add_column("Filename", style="cyan")
    table.add_column("Candidate", style="magenta")
    table.add_column("Timestamp", style="blue")
    table.add_column("Top Job Found", style="green")

    for file_path in sorted(json_files, reverse=True):
        try:
            with open(file_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)

            candidate = data.get("candidate_name", "Unknown")
            timestamp_str = data.get("timestamp", "")
            if timestamp_str:
                try:
                    dt_value = datetime.fromisoformat(timestamp_str)
                    timestamp = dt_value.strftime("%Y-%m-%d %H:%M")
                except ValueError:
                    timestamp = timestamp_str
            else:
                timestamp = datetime.fromtimestamp(file_path.stat().st_mtime).strftime(
                    "%Y-%m-%d %H:%M"
                )

            jobs = data.get("jobs", [])
            top_job = "No jobs found"
            if jobs:
                first_job = jobs[0]
                company = first_job.get("company_name", "Unknown")
                title = first_job.get("job_title", "Unknown Role")
                top_job = f"{company} - {title}"

            table.add_row(file_path.name, candidate, timestamp, top_job)

        except Exception as error:  # pragma: no cover - defensive
            table.add_row(
                file_path.name,
                "[red]Error[/red]",
                "Unknown",
                f"Failed to read: {str(error)[:20]}",
            )

    console.print(table)


def main():
    config = validate_environment()

    parser = argparse.ArgumentParser(description="AI Job Matching Agent CLI")
    subparsers = parser.add_subparsers(
        dest="command", required=True, help="Available commands"
    )

    run_parser = subparsers.add_parser(
        "run", help="Run the agent with a specified JSON profile"
    )
    run_parser.add_argument(
        "--profile",
        required=True,
        type=str,
        help="Path to the candidate profile JSON file",
    )
    run_parser.add_argument(
        "--save",
        action="store_true",
        help="Explicitly save the result to the outputs/ folder (auto-saves by default)",
    )

    subparsers.add_parser(
        "demo", help="Run the agent with a built-in demo AI Engineer profile"
    )
    subparsers.add_parser(
        "list", help="List all saved results in the outputs/ folder"
    )

    args = parser.parse_args()

    if args.command == "run":
        handle_run(args, config)
    elif args.command == "demo":
        handle_demo(args, config)
    elif args.command == "list":
        handle_list(args, config)


if __name__ == "__main__":
    main()
