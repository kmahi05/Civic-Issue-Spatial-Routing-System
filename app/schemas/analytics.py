from datetime import datetime
from typing import List, Optional, Dict
from pydantic import BaseModel, Field
from app.models.enums import DepartmentType, IssueStatus, WorkerStatus


class IssueResolveRequest(BaseModel):
    resolution_notes: Optional[str] = Field(
        default="Issue successfully remediated by field unit.",
        description="Notes summarizing the resolution work performed.",
    )
    free_worker: bool = Field(
        default=True,
        description="Whether to automatically release the assigned worker back to AVAILABLE status.",
    )


class IssueResolveResponse(BaseModel):
    success: bool
    issue_id: int
    ticket_number: str
    status: IssueStatus
    resolved_at: datetime
    resolution_duration_minutes: float = Field(
        ...,
        description="Elapsed time from report creation to resolution in minutes",
    )
    worker_id: Optional[int] = None
    worker_name: Optional[str] = None
    worker_status: Optional[WorkerStatus] = None
    resolution_notes: Optional[str] = None
    message: str


class DepartmentMetric(BaseModel):
    department_id: int
    department_name: str
    department_code: DepartmentType
    total_issues: int = 0
    open_issues: int = 0
    resolved_issues: int = 0
    total_workers: int = 0
    available_workers: int = 0
    dispatched_workers: int = 0
    avg_resolution_time_minutes: float = 0.0


class AnalyticsOverviewResponse(BaseModel):
    total_issues: int
    reported_issues: int
    assigned_issues: int
    in_progress_issues: int
    resolved_issues: int
    critical_unresolved: int
    total_workers: int
    available_workers: int
    dispatched_workers: int
    on_site_workers: int
    offline_workers: int
    avg_resolution_time_minutes: float
    department_metrics: List[DepartmentMetric]
    timestamp: datetime
