from typing import List, Optional
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.enums import WorkerStatus
from app.models.worker import Worker
from app.models.department import Department
from app.schemas.worker import (
    WorkerCreateRequest,
    WorkerResponse,
    WorkerListResponse,
)
from app.services.spatial import spatial_service


class WorkerService:
    @staticmethod
    def _format_worker_response(worker: Worker) -> WorkerResponse:
        lat, lon = spatial_service.extract_point_coordinates(worker.location)
        active_count = len([i for i in worker.assigned_issues if i.status.value in ("assigned", "in_progress")]) if worker.assigned_issues else 0

        return WorkerResponse(
            id=worker.id,
            name=worker.name,
            phone=worker.phone,
            department_id=worker.department_id,
            department_name=worker.department.name if worker.department else None,
            department_code=worker.department.code if worker.department else None,
            status=worker.status,
            latitude=lat,
            longitude=lon,
            active_assignments_count=active_count,
            created_at=worker.created_at,
            updated_at=worker.updated_at,
        )

    async def list_workers(
        self,
        session: AsyncSession,
        department_id: Optional[int] = None,
        status: Optional[WorkerStatus] = None,
        search: Optional[str] = None,
    ) -> WorkerListResponse:
        """List workers with filters for department, operational status, or search query."""
        stmt = (
            select(Worker)
            .options(selectinload(Worker.department), selectinload(Worker.assigned_issues))
            .order_by(Worker.id.asc())
        )

        if department_id:
            stmt = stmt.where(Worker.department_id == department_id)
        if status:
            stmt = stmt.where(Worker.status == status)
        if search:
            stmt = stmt.where(
                or_(
                    Worker.name.ilike(f"%{search}%"),
                    Worker.phone.ilike(f"%{search}%"),
                )
            )

        res = await session.execute(stmt)
        workers = res.scalars().all()

        formatted = [self._format_worker_response(w) for w in workers]
        return WorkerListResponse(
            total=len(formatted),
            workers=formatted,
        )

    async def get_worker_by_id(
        self,
        session: AsyncSession,
        worker_id: int,
    ) -> Optional[WorkerResponse]:
        """Fetch worker details by ID."""
        stmt = (
            select(Worker)
            .where(Worker.id == worker_id)
            .options(selectinload(Worker.department), selectinload(Worker.assigned_issues))
        )
        res = await session.execute(stmt)
        worker = res.scalar_one_or_none()
        if not worker:
            return None
        return self._format_worker_response(worker)

    async def update_worker_location(
        self,
        session: AsyncSession,
        worker_id: int,
        latitude: float,
        longitude: float,
    ) -> Optional[WorkerResponse]:
        """Update live GPS location point for a worker."""
        stmt = (
            select(Worker)
            .where(Worker.id == worker_id)
            .options(selectinload(Worker.department), selectinload(Worker.assigned_issues))
            .with_for_update()
        )
        res = await session.execute(stmt)
        worker = res.scalar_one_or_none()
        if not worker:
            return None

        worker.location = spatial_service.build_point_wkt(longitude, latitude)
        await session.commit()
        return self._format_worker_response(worker)

    async def update_worker_status(
        self,
        session: AsyncSession,
        worker_id: int,
        new_status: WorkerStatus,
    ) -> Optional[WorkerResponse]:
        """Update operational status for a worker."""
        stmt = (
            select(Worker)
            .where(Worker.id == worker_id)
            .options(selectinload(Worker.department), selectinload(Worker.assigned_issues))
            .with_for_update()
        )
        res = await session.execute(stmt)
        worker = res.scalar_one_or_none()
        if not worker:
            return None

        worker.status = new_status
        await session.commit()
        return self._format_worker_response(worker)

    async def create_worker(
        self,
        session: AsyncSession,
        data: WorkerCreateRequest,
    ) -> WorkerResponse:
        """Create a new municipal worker with PostGIS location."""
        location_geom = spatial_service.build_point_wkt(data.longitude, data.latitude)
        worker = Worker(
            name=data.name,
            phone=data.phone,
            department_id=data.department_id,
            status=data.status or WorkerStatus.AVAILABLE,
            location=location_geom,
        )
        session.add(worker)
        await session.commit()

        # Reload with department
        return await self.get_worker_by_id(session, worker.id)


# Singleton worker service
worker_service = WorkerService()
