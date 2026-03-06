from datetime import datetime
from typing import List

from pydantic import BaseModel


class ProfileValidationResponse(BaseModel):
    """Response model returned by the profile validation endpoint."""

    valid: bool
    errors: List[str]


class HealthResponse(BaseModel):
    """Response model returned by the API health check."""

    status: str
    version: str
    timestamp: datetime
