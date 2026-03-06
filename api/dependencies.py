from functools import lru_cache

from agent.core import JobMatchingAgent
from agent.scheduler import AgentScheduler
from agent.tracker import ApplicationTracker
from config import Config
from utils.storage import ResultStorage


@lru_cache()
def get_config():
    """Return a cached reference to the application configuration."""

    return Config


@lru_cache()
def get_storage() -> ResultStorage:
    """Return a singleton instance of the SQLite-backed storage."""

    return ResultStorage("data/agent_results.db")


@lru_cache()
def get_agent() -> JobMatchingAgent:
    """Return a singleton instance of the job-matching agent."""

    return JobMatchingAgent(config=get_config())


@lru_cache()
def get_tracker() -> ApplicationTracker:
    """Return the persistent application tracker instance."""

    return ApplicationTracker()


@lru_cache()
def get_scheduler() -> AgentScheduler:
    """Return a scheduler configured with the shared agent and storage."""

    return AgentScheduler(agent=get_agent(), storage=get_storage(), config=get_config())
