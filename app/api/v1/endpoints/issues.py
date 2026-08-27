from typing import Optional
from fastapi import APIRouter, Depends, status, HTTPException, Query, Path
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.enums import IssueStatus, IssueSeverity
from app.schemas.issue import IssueCreateRequest, IssueResponse, IssueListResponse
from app.schemas.analytics import IssueResolveRequest, IssueResolveResponse
from app.services.issue import issue_service

router = APIRouter()


@router.post(
    "/report",
    response_model=IssueResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Report Civic Issue & Automatic Dispatch",
    description=(
        "Citizen reporting endpoint: Ingests natural language issue description with GPS coordinates, "
        "runs AI LLM triage to categorize department & severity, executes PostGIS proximity search, "
        "ranks candidates via multi-factor algorithm, and atomically dispatches the optimal worker."
    ),
)
async def report_issue(
    payload: IssueCreateRequest,
    db: AsyncSession = Depends(get_db),
) -> IssueResponse:
    return await issue_service.create_and_dispatch_issue(
        session=db,
        data=payload,
    )


@router.post(
    "/{issue_id}/resolve",
    response_model=IssueResolveResponse,
    status_code=status.HTTP_200_OK,
    summary="Resolve Incident & Release Field Worker",
    description=(
        "Marks an incident ticket as RESOLVED, records resolution duration, and automatically releases "
        "the assigned technician back to AVAILABLE status."
    ),
)
async def resolve_issue(
    payload: IssueResolveRequest,
    issue_id: int = Path(..., description="ID of the civic issue to resolve"),
    db: AsyncSession = Depends(get_db),
) -> IssueResolveResponse:
    result = await issue_service.resolve_issue(
        session=db,
        issue_id=issue_id,
        resolution_notes=payload.resolution_notes,
        free_worker=payload.free_worker,
    )
    if not result.success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=result.message,
        )
    return result


@router.get(
    "/{identifier}",
    response_model=IssueResponse,
    status_code=status.HTTP_200_OK,
    summary="Track Incident Ticket Status",
    description="Retrieve live status and assigned technician details using numeric database ID or public ticket number (e.g. CIVIC-2026-1001).",
)
async def get_issue_status(
    identifier: str = Path(..., description="Issue ID (e.g. '12') or Ticket Number (e.g. 'CIVIC-2026-1001')"),
    db: AsyncSession = Depends(get_db),
) -> IssueResponse:
    issue = await issue_service.get_issue_by_id_or_ticket(
        session=db,
        identifier=identifier,
    )
    if not issue:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Civic issue with identifier '{identifier}' was not found.",
        )
    return issue


@router.get(
    "",
    response_model=IssueListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Civic Issues (Paginated & Filterable)",
    description="Retrieve a paginated list of municipal issues with optional filtering by status, department, severity, and search keywords.",
)
async def list_issues(
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page"),
    status: Optional[IssueStatus] = Query(default=None, description="Filter by issue status"),
    department_id: Optional[int] = Query(default=None, description="Filter by department ID"),
    severity: Optional[IssueSeverity] = Query(default=None, description="Filter by severity"),
    search: Optional[str] = Query(default=None, description="Search term in title, description, or address"),
    db: AsyncSession = Depends(get_db),
) -> IssueListResponse:
    return await issue_service.list_issues(
        session=db,
        page=page,
        page_size=page_size,
        status=status,
        department_id=department_id,
        severity=severity,
        search=search,
    )
