from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field
from app.models.enums import WorkerStatus, DepartmentType


class WorkerCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100, description="Worker full name")
    phone: Optional[str] = Field(None, max_length=30, description="Phone contact")
    department_id: int = Field(..., description="Assigned municipal department ID")
    latitude: float = Field(..., ge=-90.0, le=90.0, description="Initial GPS latitude")
    longitude: float = Field(..., ge=-180.0, le=180.0, description="Initial GPS longitude")
    status: Optional[WorkerStatus] = Field(
        default=WorkerStatus.AVAILABLE,
        description="Initial operational status",
    )


class WorkerLocationUpdate(BaseModel):
    latitude: float = Field(..., ge=-90.0, le=90.0, description="Current GPS latitude")
    longitude: float = Field(..., ge=-180.0, le=180.0, description="Current GPS longitude")


class WorkerStatusUpdate(BaseModel):
    status: WorkerStatus = Field(..., description="Target operational status")


class WorkerResponse(BaseModel):
    id: int
    name: str
    phone: Optional[str] = None
    department_id: int
    department_name: Optional[str] = None
    department_code: Optional[DepartmentType] = None
    status: WorkerStatus
    latitude: float
    longitude: float
    active_assignments_count: int = 0
    created_at: datetime
    updated_at: datetime


class WorkerListResponse(BaseModel):
    total: int = Field(..., description="Total workers matching filter")
    workers: List[WorkerResponse]
