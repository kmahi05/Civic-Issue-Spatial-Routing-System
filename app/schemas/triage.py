from typing import List, Optional
from pydantic import BaseModel, Field
from app.models.enums import DepartmentType, IssueSeverity


class TriageRequest(BaseModel):
    description: str = Field(
        ...,
        min_length=5,
        max_length=4000,
        description="Natural language description of the civic incident reported by the citizen.",
        examples=["A deep 3-foot pothole on Main St is causing cars to swerve and blowing tires."],
    )
    title: Optional[str] = Field(
        default=None,
        max_length=255,
        description="Optional citizen-provided title.",
    )
    address_hint: Optional[str] = Field(
        default=None,
        max_length=255,
        description="Optional address or landmark hint.",
    )


class TriageResult(BaseModel):
    department: DepartmentType = Field(
        ...,
        description="Grounded municipal department responsible for handling the issue.",
    )
    severity: IssueSeverity = Field(
        ...,
        description="Assessed severity level of the incident: low, medium, high, critical.",
    )
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Model confidence score between 0.0 and 1.0.",
    )
    reasoning: str = Field(
        ...,
        description="Concise rationale explaining the department routing and severity assignment.",
    )
    title_suggestion: str = Field(
        ...,
        max_length=255,
        description="Concise, standardized title for the municipal incident ticket.",
    )
    extracted_tags: List[str] = Field(
        default_factory=list,
        description="Extracted civic keywords and hazard categories.",
    )
    requires_immediate_evacuation: bool = Field(
        default=False,
        description="Flag indicating if the issue presents an immediate life-safety emergency.",
    )
    source: str = Field(
        default="llm",
        description="Source of the classification: 'llm' or 'heuristic_fallback'.",
    )
