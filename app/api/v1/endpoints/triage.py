from fastapi import APIRouter, status
from app.schemas.triage import TriageRequest, TriageResult
from app.services.triage import triage_service

router = APIRouter()


@router.post(
    "/classify",
    response_model=TriageResult,
    status_code=status.HTTP_200_OK,
    summary="AI Civic Incident Triage",
    description=(
        "Analyzes natural language complaint descriptions using OpenRouter LLM orchestration "
        "or deterministic heuristics to extract grounded municipal department, severity level, "
        "and emergency flags."
    ),
)
async def classify_incident(payload: TriageRequest) -> TriageResult:
    return await triage_service.classify_issue(
        description=payload.description,
        title=payload.title,
        address_hint=payload.address_hint,
    )
