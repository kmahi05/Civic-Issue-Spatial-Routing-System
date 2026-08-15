from typing import List, Optional
from pydantic import BaseModel, Field
from app.models.enums import WorkerStatus


class Coordinate(BaseModel):
    latitude: float = Field(
        ...,
        ge=-90.0,
        le=90.0,
        description="Latitude in decimal degrees (-90.0 to 90.0)",
        examples=[40.758896],
    )
    longitude: float = Field(
        ...,
        ge=-180.0,
        le=180.0,
        description="Longitude in decimal degrees (-180.0 to 180.0)",
        examples=[-73.985130],
    )


class WorkerCandidate(BaseModel):
    worker_id: int = Field(..., description="Unique worker database identifier")
    name: str = Field(..., description="Worker full name")
    phone: Optional[str] = Field(None, description="Contact phone number")
    department_id: int = Field(..., description="Department identifier")
    status: WorkerStatus = Field(..., description="Worker operational status")
    latitude: float = Field(..., description="Worker current latitude")
    longitude: float = Field(..., description="Worker current longitude")
    distance_km: float = Field(..., ge=0.0, description="Geodesic distance to incident in kilometers")


class SpatialQueryRequest(BaseModel):
    latitude: float = Field(..., ge=-90.0, le=90.0, description="Incident latitude")
    longitude: float = Field(..., ge=-180.0, le=180.0, description="Incident longitude")
    department_id: int = Field(..., description="Responsible municipal department ID")
    radius_km: Optional[float] = Field(
        default=15.0,
        ge=0.1,
        le=100.0,
        description="Search radius in kilometers",
    )
    expand_if_empty: Optional[bool] = Field(
        default=True,
        description="Automatically expand search radius if no workers are found in initial radius",
    )


class SpatialQueryResponse(BaseModel):
    incident_location: Coordinate
    department_id: int
    search_radius_km: float
    total_candidates: int
    candidates: List[WorkerCandidate]
