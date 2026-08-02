from datetime import datetime, timezone
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = Field(default="healthy", description="Application health status")
    app_name: str = Field(..., description="Application name")
    version: str = Field(..., description="Application semantic version")
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="Current UTC timestamp",
    )
    database_status: str = Field(default="not_checked", description="Database connectivity status")
