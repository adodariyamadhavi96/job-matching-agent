import os
import logging
from dotenv import load_dotenv

load_dotenv(override=True)


class Config:
    """Application configuration and environment validation."""

    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
    TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")

    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

    @classmethod
    def validate(cls, require_keys: bool = True):
        missing_keys = []

        if require_keys:
            if not cls.GEMINI_API_KEY or cls.GEMINI_API_KEY == "your_gemini_api_key_here":
                missing_keys.append("GEMINI_API_KEY")

            if not cls.TAVILY_API_KEY or cls.TAVILY_API_KEY == "your_tavily_api_key_here":
                missing_keys.append("TAVILY_API_KEY")

        if missing_keys:
            error_msg = (
                f"Missing required environment variables: {', '.join(missing_keys)}.\n"
                "Please check your .env file. \n"
                "- Get Gemini API key at: https://aistudio.google.com\n"
                "- Get Tavily API key at: https://app.tavily.com/home"
            )
            raise ValueError(error_msg)


logging.basicConfig(
    level=getattr(logging, Config.LOG_LEVEL, logging.INFO),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)

logger = logging.getLogger(__name__)

Config.validate(require_keys=False)
logger.info("Configuration loaded successfully.")
