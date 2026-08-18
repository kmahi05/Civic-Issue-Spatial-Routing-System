from fastapi import APIRouter, Depends, status, Path
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.schemas.assignment import AssignmentResult, ManualAssignRequest
from app.services.assignment import assignment_service

router = APIRouter()


@router.post(
    "/{issue_id}/auto-dispatch",
    response_model=AssignmentResult,
    status_code=status.HTTP_200_OK,
    summary="Automatic Concurrency-Safe Worker Dispatch",
    description=(
        "Retrieves the incident, runs PostGIS spatial proximity and multi-factor ranking, "
        "and executes an atomic row-locked transaction (`SELECT ... FOR UPDATE`) to dispatch the nearest qualified available worker."
    ),
)
async def auto_dispatch_issue(
    issue_id: int = Path(..., description="ID of the civic issue to dispatch"),
    db: AsyncSession = Depends(get_db),
) -> AssignmentResult:
    return await assignment_service.auto_dispatch_issue(
        session=db,
        issue_id=issue_id,
    )


@router.post(
    "/{issue_id}/manual-dispatch",
    response_model=AssignmentResult,
    status_code=status.HTTP_200_OK,
    summary="Manual Worker Dispatch Override",
    description="Manually assigns a specific field worker to an incident with database row locking.",
)
async def manual_dispatch_issue(
    payload: ManualAssignRequest,
    issue_id: int = Path(..., description="ID of the civic issue to dispatch"),
    db: AsyncSession = Depends(get_db),
) -> AssignmentResult:
    return await assignment_service.manual_dispatch_worker(
        session=db,
        issue_id=issue_id,
        worker_id=payload.worker_id,
        override_reason=payload.override_reason,
    )
