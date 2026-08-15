from typing import List, Optional, Dict
from pydantic import BaseModel, Field
from app.models.enums import IssueSeverity
from app.schemas.spatial import WorkerCandidate


class OptimizationWeights(BaseModel):
    severity_weight: float = Field(
        default=1.0,
        ge=0.1,
        le=5.0,
        description="Multiplier for issue severity score (default: 1.0)",
    )
    distance_decay_factor: float = Field(
        default=3.5,
        ge=0.0,
        le=20.0,
        description="Penalty points deducted per kilometer of distance (default: 3.5 pts/km)",
    )
    emergency_bonus: float = Field(
        default=25.0,
        ge=0.0,
        le=100.0,
        description="Additional score bonus for life-safety emergency incidents",
    )


class RankedWorkerCandidate(BaseModel):
    worker: WorkerCandidate
    rank: int = Field(..., ge=1, description="Rank position (1 = highest recommended dispatch)")
    distance_km: float = Field(..., ge=0.0, description="Geodesic distance to incident in kilometers")
    severity_score: float = Field(..., description="Calculated base severity component")
    distance_penalty: float = Field(..., description="Penalty deducted for geographic distance")
    urgency_bonus: float = Field(..., description="Bonus added for urgent / emergency factors")
    composite_score: float = Field(..., description="Final calculated algorithmic suitability score (0-100+)")
    score_breakdown: Dict[str, float] = Field(
        default_factory=dict,
        description="Detailed numeric components contributing to composite score",
    )


class OptimizationRequest(BaseModel):
    incident_latitude: float = Field(..., ge=-90.0, le=90.0, description="Incident latitude")
    incident_longitude: float = Field(..., ge=-180.0, le=180.0, description="Incident longitude")
    department_id: int = Field(..., description="Target department identifier")
    severity: IssueSeverity = Field(default=IssueSeverity.MEDIUM, description="Assessed issue severity")
    requires_immediate_evacuation: bool = Field(
        default=False,
        description="Whether incident requires immediate evacuation/emergency dispatch",
    )
    confidence: float = Field(
        default=0.90,
        ge=0.0,
        le=1.0,
        description="AI triage classification confidence",
    )
    weights: Optional[OptimizationWeights] = Field(
        default=None,
        description="Optional custom weights for scoring calculation",
    )
    candidates: Optional[List[WorkerCandidate]] = Field(
        default=None,
        description="Optional pre-fetched worker candidates (if omitted, query DB)",
    )


class OptimizationResult(BaseModel):
    best_candidate: Optional[RankedWorkerCandidate] = Field(
        None,
        description="Top-ranked candidate recommended for automatic dispatch",
    )
    all_ranked_candidates: List[RankedWorkerCandidate] = Field(
        default_factory=list,
        description="Full ranked list of available candidate workers",
    )
    total_evaluated: int = Field(..., description="Total candidate pool evaluated")
    dispatch_recommended: bool = Field(..., description="True if a qualified worker meets dispatch threshold")
    optimization_summary: str = Field(..., description="Human-readable rationale for selection")
