import random
from datetime import datetime, timezone
from typing import Optional, List
from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.enums import DepartmentType, IssueSeverity, IssueStatus, WorkerStatus
from app.models.department import Department
from app.models.worker import Worker
from app.models.issue import Issue
from app.models.dispatch_log import DispatchLog
from app.schemas.issue import (
    IssueCreateRequest,
    IssueResponse,
    IssueListResponse,
    AssignedWorkerSummary,
)
from app.services.triage import triage_service
from app.services.spatial import spatial_service
from app.services.optimizer import dispatch_optimizer
from app.services.assignment import assignment_service


class IssueService:
    @staticmethod
    def _format_issue_response(
        issue: Issue,
        dispatch_dist_km: Optional[float] = None,
        dispatch_priority: Optional[float] = None,
        triage_source: str = "llm",
    ) -> IssueResponse:
        lat, lon = spatial_service.extract_point_coordinates(issue.location)

        assigned_worker_summary = None
        if issue.assigned_worker:
            assigned_worker_summary = AssignedWorkerSummary(
                worker_id=issue.assigned_worker.id,
                name=issue.assigned_worker.name,
                phone=issue.assigned_worker.phone,
                distance_km=dispatch_dist_km,
                priority_score=dispatch_priority,
            )
        elif issue.assigned_worker_id:
            assigned_worker_summary = AssignedWorkerSummary(
                worker_id=issue.assigned_worker_id,
                name=f"Worker #{issue.assigned_worker_id}",
                distance_km=dispatch_dist_km,
                priority_score=dispatch_priority,
            )

        return IssueResponse(
            id=issue.id,
            ticket_number=issue.ticket_number,
            title=issue.title,
            raw_description=issue.raw_description,
            department_id=issue.department_id,
            department_name=issue.department.name if issue.department else None,
            department_code=issue.department.code if issue.department else None,
            severity=issue.severity,
            status=issue.status,
            latitude=lat,
            longitude=lon,
            address_text=issue.address_text,
            citizen_contact=issue.citizen_contact,
            assigned_worker=assigned_worker_summary,
            triage_confidence=issue.triage_confidence or 0.0,
            triage_reasoning=issue.triage_reasoning,
            triage_source=triage_source,
            created_at=issue.created_at,
            assigned_at=issue.assigned_at,
            resolved_at=issue.resolved_at,
        )

    async def create_and_dispatch_issue(
        self,
        session: AsyncSession,
        data: IssueCreateRequest,
    ) -> IssueResponse:
        """Complete citizen ingestion pipeline: AI triage -> PostGIS candidate search -> multi-factor optimization -> atomic dispatch."""
        # 1. AI Incident Triage
        triage = await triage_service.classify_issue(
            description=data.description,
            title=data.title,
            address_hint=data.address_text,
        )

        # 2. Retrieve grounded Department
        dept_stmt = select(Department).where(Department.code == triage.department)
        dept_res = await session.execute(dept_stmt)
        dept = dept_res.scalar_one_or_none()
        dept_id = dept.id if dept else None

        # 3. Create Ticket Number and PostGIS Geometry
        now = datetime.now(timezone.utc)
        rand_suffix = random.randint(1000, 9999)
        ticket_number = f"CIVIC-{now.year}-{rand_suffix}"

        issue_geom = spatial_service.build_point_wkt(data.longitude, data.latitude)
        title = data.title or triage.title_suggestion

        issue = Issue(
            ticket_number=ticket_number,
            title=title,
            raw_description=data.description,
            department_id=dept_id,
            severity=triage.severity,
            status=IssueStatus.REPORTED,
            location=issue_geom,
            address_text=data.address_text,
            citizen_contact=data.citizen_contact,
            triage_confidence=triage.confidence,
            triage_reasoning=triage.reasoning,
            created_at=now,
        )
        session.add(issue)
        await session.flush()  # Generate issue.id

        # 4. Spatial Proximity & Multi-Factor Optimization
        dist_km = None
        priority_score = None

        if dept_id:
            candidates = await spatial_service.find_candidate_workers(
                session=session,
                incident_lat=data.latitude,
                incident_lon=data.longitude,
                department_id=dept_id,
                expand_if_empty=True,
            )

            optimization = dispatch_optimizer.rank_candidates(
                candidates=candidates,
                severity=triage.severity,
                confidence=triage.confidence,
                requires_immediate_evacuation=triage.requires_immediate_evacuation,
            )

            # 5. Concurrency-safe atomic dispatch
            if optimization.all_ranked_candidates:
                success, worker, log, msg = await assignment_service.atomic_assign_worker(
                    session=session,
                    issue=issue,
                    ranked_candidates=optimization.all_ranked_candidates,
                )
                if success and log:
                    dist_km = log.calculated_distance_km
                    priority_score = log.priority_score

        await session.commit()

        # Reload relationships
        stmt_reload = (
            select(Issue)
            .where(Issue.id == issue.id)
            .options(selectinload(Issue.department), selectinload(Issue.assigned_worker))
        )
        reload_res = await session.execute(stmt_reload)
        reloaded_issue = reload_res.scalar_one_or_none() or issue

        return self._format_issue_response(
            issue=reloaded_issue,
            dispatch_dist_km=dist_km,
            dispatch_priority=priority_score,
            triage_source=triage.source,
        )

    async def get_issue_by_id_or_ticket(
        self,
        session: AsyncSession,
        identifier: str,
    ) -> Optional[IssueResponse]:
        """Fetch an issue by numeric database ID or public ticket string (e.g. CIVIC-2026-1001)."""
        stmt = (
            select(Issue)
            .options(
                selectinload(Issue.department),
                selectinload(Issue.assigned_worker),
                selectinload(Issue.dispatch_logs),
            )
        )

        if identifier.isdigit():
            stmt = stmt.where(Issue.id == int(identifier))
        else:
            stmt = stmt.where(Issue.ticket_number == identifier.strip().upper())

        res = await session.execute(stmt)
        issue = res.scalar_one_or_none()
        if not issue:
            return None

        dist_km = None
        priority = None
        if issue.dispatch_logs:
            latest_log = max(issue.dispatch_logs, key=lambda l: l.dispatched_at)
            dist_km = latest_log.calculated_distance_km
            priority = latest_log.priority_score

        return self._format_issue_response(issue, dispatch_dist_km=dist_km, dispatch_priority=priority)

    async def list_issues(
        self,
        session: AsyncSession,
        page: int = 1,
        page_size: int = 20,
        status: Optional[IssueStatus] = None,
        department_id: Optional[int] = None,
        severity: Optional[IssueSeverity] = None,
        search: Optional[str] = None,
    ) -> IssueListResponse:
        """Paginated list of issues with optional multi-attribute filters."""
        stmt = select(Issue).options(
            selectinload(Issue.department),
            selectinload(Issue.assigned_worker),
            selectinload(Issue.dispatch_logs),
        )

        count_stmt = select(func.count(Issue.id))

        # Apply filters
        if status:
            stmt = stmt.where(Issue.status == status)
            count_stmt = count_stmt.where(Issue.status == status)
        if department_id:
            stmt = stmt.where(Issue.department_id == department_id)
            count_stmt = count_stmt.where(Issue.department_id == department_id)
        if severity:
            stmt = stmt.where(Issue.severity == severity)
            count_stmt = count_stmt.where(Issue.severity == severity)
        if search:
            search_clause = or_(
                Issue.title.ilike(f"%{search}%"),
                Issue.raw_description.ilike(f"%{search}%"),
                Issue.ticket_number.ilike(f"%{search}%"),
                Issue.address_text.ilike(f"%{search}%"),
            )
            stmt = stmt.where(search_clause)
            count_stmt = count_stmt.where(search_clause)

        total_res = await session.execute(count_stmt)
        total = total_res.scalar() or 0

        # Pagination & Ordering
        offset = (page - 1) * page_size
        stmt = stmt.order_by(Issue.created_at.desc()).offset(offset).limit(page_size)

        res = await session.execute(stmt)
        issues = res.scalars().all()

        formatted_issues: List[IssueResponse] = []
        for iss in issues:
            dist_km = None
            priority = None
            if iss.dispatch_logs:
                latest_log = max(iss.dispatch_logs, key=lambda l: l.dispatched_at)
                dist_km = latest_log.calculated_distance_km
                priority = latest_log.priority_score
            formatted_issues.append(
                self._format_issue_response(iss, dispatch_dist_km=dist_km, dispatch_priority=priority)
            )

        return IssueListResponse(
            total=total,
            page=page,
            page_size=page_size,
            issues=formatted_issues,
        )

    async def resolve_issue(
        self,
        session: AsyncSession,
        issue_id: int,
        resolution_notes: Optional[str] = None,
        free_worker: bool = True,
    ):
        """Mark an issue as resolved, log duration, and optionally release the assigned worker."""
        from app.schemas.analytics import IssueResolveResponse

        now = datetime.now(timezone.utc)

        # Lock issue row
        stmt = (
            select(Issue)
            .where(Issue.id == issue_id)
            .options(selectinload(Issue.assigned_worker))
            .with_for_update()
        )
        res = await session.execute(stmt)
        issue = res.scalar_one_or_none()

        if not issue:
            return IssueResolveResponse(
                success=False,
                issue_id=issue_id,
                ticket_number="N/A",
                status=IssueStatus.REPORTED,
                resolved_at=now,
                resolution_duration_minutes=0.0,
                message=f"Issue with ID {issue_id} not found.",
            )

        issue.status = IssueStatus.RESOLVED
        issue.resolved_at = now

        duration_min = round(
            max(0.0, (now - issue.created_at).total_seconds() / 60.0), 2
        )

        released_worker_name = None
        released_worker_status = None
        released_worker_id = None

        if free_worker and issue.assigned_worker_id:
            w_stmt = select(Worker).where(Worker.id == issue.assigned_worker_id).with_for_update()
            w_res = await session.execute(w_stmt)
            worker = w_res.scalar_one_or_none()
            if worker:
                worker.status = WorkerStatus.AVAILABLE
                released_worker_name = worker.name
                released_worker_status = worker.status
                released_worker_id = worker.id

        await session.commit()

        msg = (
            f"Ticket {issue.ticket_number} marked RESOLVED in {duration_min:.1f} minutes. "
            + (f"Worker '{released_worker_name}' released back to AVAILABLE." if released_worker_name else "")
        )

        return IssueResolveResponse(
            success=True,
            issue_id=issue.id,
            ticket_number=issue.ticket_number,
            status=issue.status,
            resolved_at=now,
            resolution_duration_minutes=duration_min,
            worker_id=released_worker_id,
            worker_name=released_worker_name,
            worker_status=released_worker_status,
            resolution_notes=resolution_notes,
            message=msg,
        )


# Singleton issue service
issue_service = IssueService()
