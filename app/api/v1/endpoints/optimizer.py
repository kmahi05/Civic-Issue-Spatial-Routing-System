from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.schemas.optimizer import OptimizationRequest, OptimizationResult
from app.services.optimizer import dispatch_optimizer

router = APIRouter()


@router.post(
    "/rank",
    response_model=OptimizationResult,
    status_code=status.HTTP_200_OK,
    summary="Multi-Factor Algorithmic Worker Ranking",
    description=(
        "Scores and ranks available workers by evaluating geodesic proximity against triage severity, "
        "AI confidence, and emergency evacuation bonuses to select the optimal dispatch unit."
    ),
)
async def rank_dispatch_candidates(
    payload: OptimizationRequest,
    db: AsyncSession = Depends(get_db),
) -> OptimizationResult:
    if payload.candidates is not None:
        # Evaluate explicitly supplied candidates
        return dispatch_optimizer.rank_candidates(
            candidates=payload.candidates,
            severity=payload.severity,
            confidence=payload.confidence,
            requires_immediate_evacuation=payload.requires_immediate_evacuation,
            weights=payload.weights,
        )

    # Otherwise, execute end-to-end spatial retrieval and ranking from database
    return await dispatch_optimizer.optimize_dispatch_from_db(
        session=db,
        incident_lat=payload.incident_latitude,
        incident_lon=payload.incident_longitude,
        department_id=payload.department_id,
        severity=payload.severity,
        confidence=payload.confidence,
        requires_immediate_evacuation=payload.requires_immediate_evacuation,
        weights=payload.weights,
    )
