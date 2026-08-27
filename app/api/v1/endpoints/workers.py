from typing import Optional
from fastapi import APIRouter, Depends, status, HTTPException, Query, Path
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.enums import WorkerStatus
from app.schemas.worker import (
    WorkerCreateRequest,
    WorkerLocationUpdate,
    WorkerStatusUpdate,
    WorkerResponse,
    WorkerListResponse,
)
from app.services.worker import worker_service

router = APIRouter()


@router.get(
    "",
    response_model=WorkerListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Municipal Workers",
    description="Retrieve all municipal field personnel with optional filters for department, operational status, and name search.",
)
async def list_workers(
    department_id: Optional[int] = Query(default=None, description="Filter by department ID"),
    status: Optional[WorkerStatus] = Query(default=None, description="Filter by status (available, dispatched, on_site, offline)"),
    search: Optional[str] = Query(default=None, description="Search by name or phone"),
    db: AsyncSession = Depends(get_db),
) -> WorkerListResponse:
    return await worker_service.list_workers(
        session=db,
        department_id=department_id,
        status=status,
        search=search,
    )


@router.post(
    "",
    response_model=WorkerResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register Municipal Field Worker",
    description="Add a new qualified field technician to a department with initial GPS coordinates.",
)
async def create_worker(
    payload: WorkerCreateRequest,
    db: AsyncSession = Depends(get_db),
) -> WorkerResponse:
    return await worker_service.create_worker(
        session=db,
        data=payload,
    )


@router.get(
    "/{worker_id}",
    response_model=WorkerResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Worker Profile",
    description="Retrieve detailed worker profile with live location and current assignment status.",
)
async def get_worker(
    worker_id: int = Path(..., description="Worker database ID"),
    db: AsyncSession = Depends(get_db),
) -> WorkerResponse:
    worker = await worker_service.get_worker_by_id(session=db, worker_id=worker_id)
    if not worker:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Worker with ID {worker_id} not found.",
        )
    return worker


@router.patch(
    "/{worker_id}/location",
    response_model=WorkerResponse,
    status_code=status.HTTP_200_OK,
    summary="Update Live Worker GPS Coordinates",
    description="Mobile field ping endpoint to update technician real-time latitude and longitude in PostGIS.",
)
async def update_worker_location(
    payload: WorkerLocationUpdate,
    worker_id: int = Path(..., description="Worker database ID"),
    db: AsyncSession = Depends(get_db),
) -> WorkerResponse:
    worker = await worker_service.update_worker_location(
        session=db,
        worker_id=worker_id,
        latitude=payload.latitude,
        longitude=payload.longitude,
    )
    if not worker:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Worker with ID {worker_id} not found.",
        )
    return worker


@router.patch(
    "/{worker_id}/status",
    response_model=WorkerResponse,
    status_code=status.HTTP_200_OK,
    summary="Update Worker Operational Status",
    description="Toggle technician status between available, dispatched, on_site, and offline.",
)
async def update_worker_status(
    payload: WorkerStatusUpdate,
    worker_id: int = Path(..., description="Worker database ID"),
    db: AsyncSession = Depends(get_db),
) -> WorkerResponse:
    worker = await worker_service.update_worker_status(
        session=db,
        worker_id=worker_id,
        new_status=payload.status,
    )
    if not worker:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Worker with ID {worker_id} not found.",
        )
    return worker
