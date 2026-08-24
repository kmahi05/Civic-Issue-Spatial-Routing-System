from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field
from app.models.enums import DepartmentType, IssueSeverity, IssueStatus


class IssueCreateRequest(BaseModel):
    description: str = Field(
        ...,
        min_length=8,
        max_length=4000,
        description="Natural language description of the civic problem.",
        examples=["Deep 3-foot pothole on 8th Ave near 23rd St damaging car rims and tires."],
    )
    latitude: float = Field(
        ...,
        ge=-90.0,
        le=90.0,
        description="GPS Latitude of incident location.",
        examples=[40.7445],
    )
    longitude: float = Field(
        ...,
        ge=-180.0,
        le=180.0,
        description="GPS Longitude of incident location.",
        examples=[-73.9985],
    )
    title: Optional[str] = Field(
        None,
        max_length=255,
        description="Optional title provided by citizen.",
    )
    address_text: Optional[str] = Field(
        None,
        max_length=255,
        description="Optional street address or landmark hint.",
        examples=["8th Ave & W 23rd St, New York, NY"],
    )
    citizen_contact: Optional[str] = Field(
        None,
        max_length=100,
        description="Optional email or phone for tracking updates.",
        examples=["citizen@example.com"],
    )


class AssignedWorkerSummary(BaseModel):
    worker_id: int
    name: str
    phone: Optional[str] = None
    distance_km: Optional[float] = None
    priority_score: Optional[float] = None


class IssueResponse(BaseModel):
    id: int
    ticket_number: str
    title: str
    raw_description: str
    department_id: Optional[int] = None
    department_name: Optional[str] = None
    department_code: Optional[DepartmentType] = None
    severity: IssueSeverity
    status: IssueStatus
    latitude: float
    longitude: float
    address_text: Optional[str] = None
    citizen_contact: Optional[str] = None
    assigned_worker: Optional[AssignedWorkerSummary] = None
    triage_confidence: float = 0.0
    triage_reasoning: Optional[str] = None
    triage_source: str = "llm"
    created_at: datetime
    assigned_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None


class IssueListResponse(BaseModel):
    total: int = Field(..., description="Total count of issues matching filters")
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    issues: List[IssueResponse]
