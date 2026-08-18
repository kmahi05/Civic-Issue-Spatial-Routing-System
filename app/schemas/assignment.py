from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field
from app.models.enums import IssueStatus, WorkerStatus


class AssignmentResult(BaseModel):
    success: bool = Field(..., description="True if worker assignment succeeded")
    issue_id: int = Field(..., description="Incident issue identifier")
    ticket_number: str = Field(..., description="Incident ticket number")
    worker_id: Optional[int] = Field(None, description="Dispatched worker identifier")
    worker_name: Optional[str] = Field(None, description="Dispatched worker name")
    worker_phone: Optional[str] = Field(None, description="Dispatched worker contact")
    worker_status: Optional[WorkerStatus] = Field(None, description="New worker status")
    issue_status: IssueStatus = Field(..., description="Updated issue status")
    distance_km: Optional[float] = Field(None, description="Calculated distance in km")
    priority_score: Optional[float] = Field(None, description="Computed dispatch priority score")
    assigned_at: Optional[datetime] = Field(None, description="Timestamp of assignment commit")
    message: str = Field(..., description="Detailed dispatch execution message")


class ManualAssignRequest(BaseModel):
    worker_id: int = Field(..., description="Target worker ID to dispatch")
    override_reason: Optional[str] = Field(
        default="Manual dispatcher override",
        description="Reason for manual dispatch",
    )
