from datetime import datetime, timezone
from typing import List, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import WorkerStatus, IssueStatus
from app.models.worker import Worker
from app.models.issue import Issue
from app.models.dispatch_log import DispatchLog
from app.schemas.optimizer import RankedWorkerCandidate
from app.schemas.assignment import AssignmentResult
from app.services.spatial import spatial_service
from app.services.optimizer import dispatch_optimizer


class AssignmentService:
    async def atomic_assign_worker(
        self,
        session: AsyncSession,
        issue: Issue,
        ranked_candidates: List[RankedWorkerCandidate],
        notes: Optional[str] = None,
    ) -> Tuple[bool, Optional[Worker], Optional[DispatchLog], str]:
        """Attempt to atomically lock and assign the highest-ranked available worker from the pool."""
        now = datetime.now(timezone.utc)

        for ranked_cand in ranked_candidates:
            worker_id = ranked_cand.worker.worker_id

            # Apply pessimistic row lock (SELECT ... FOR UPDATE) to prevent race condition double-booking
            stmt = select(Worker).where(Worker.id == worker_id).with_for_update()
            result = await session.execute(stmt)
            locked_worker = result.scalar_one_or_none()

            # Verify the worker is still AVAILABLE under the row lock
            if locked_worker and locked_worker.status == WorkerStatus.AVAILABLE:
                # 1. Transition worker status
                locked_worker.status = WorkerStatus.DISPATCHED

                # 2. Transition issue status and assignment
                issue.assigned_worker_id = locked_worker.id
                issue.status = IssueStatus.ASSIGNED
                issue.assigned_at = now

                # 3. Create dispatch audit log
                dispatch_log = DispatchLog(
                    issue_id=issue.id,
                    worker_id=locked_worker.id,
                    calculated_distance_km=ranked_cand.distance_km,
                    priority_score=ranked_cand.composite_score,
                    dispatched_at=now,
                    notes=notes or f"Automated atomic dispatch: Rank {ranked_cand.rank} unit ({ranked_cand.distance_km:.2f} km away)",
                )
                session.add(dispatch_log)

                msg = (
                    f"Worker '{locked_worker.name}' (ID {locked_worker.id}) successfully dispatched "
                    f"under row lock to ticket {issue.ticket_number}."
                )
                return True, locked_worker, dispatch_log, msg

        # If loop exhausts without a claim
        msg = f"All {len(ranked_candidates)} candidate workers were unavailable or claimed by concurrent dispatches."
        return False, None, None, msg

    async def auto_dispatch_issue(
        self,
        session: AsyncSession,
        issue_id: int,
    ) -> AssignmentResult:
        """Fetch an issue, compute spatial ranking, and atomically dispatch the best qualified worker."""
        # Lock the issue row
        issue_stmt = select(Issue).where(Issue.id == issue_id).with_for_update()
        issue_res = await session.execute(issue_stmt)
        issue = issue_res.scalar_one_or_none()

        if not issue:
            return AssignmentResult(
                success=False,
                issue_id=issue_id,
                ticket_number="N/A",
                issue_status=IssueStatus.REPORTED,
                message=f"Issue with ID {issue_id} not found.",
            )

        if issue.status == IssueStatus.ASSIGNED and issue.assigned_worker_id:
            return AssignmentResult(
                success=True,
                issue_id=issue.id,
                ticket_number=issue.ticket_number,
                worker_id=issue.assigned_worker_id,
                issue_status=issue.status,
                assigned_at=issue.assigned_at,
                message=f"Issue {issue.ticket_number} is already assigned to worker ID {issue.assigned_worker_id}.",
            )

        if not issue.department_id:
            return AssignmentResult(
                success=False,
                issue_id=issue.id,
                ticket_number=issue.ticket_number,
                issue_status=issue.status,
                message="Issue has not been triaged to a municipal department yet.",
            )

        # Extract incident coordinates
        lat, lon = spatial_service.extract_point_coordinates(issue.location)

        # Find candidates and rank them algorithmically
        optimization = await dispatch_optimizer.optimize_dispatch_from_db(
            session=session,
            incident_lat=lat,
            incident_lon=lon,
            department_id=issue.department_id,
            severity=issue.severity,
            confidence=issue.triage_confidence or 0.90,
            requires_immediate_evacuation=False,
        )

        if not optimization.all_ranked_candidates:
            await session.commit()
            return AssignmentResult(
                success=False,
                issue_id=issue.id,
                ticket_number=issue.ticket_number,
                issue_status=issue.status,
                message="No qualified available workers found within the operational search radius.",
            )

        # Execute concurrency-safe atomic assignment
        success, worker, log, message = await self.atomic_assign_worker(
            session=session,
            issue=issue,
            ranked_candidates=optimization.all_ranked_candidates,
        )

        await session.commit()

        return AssignmentResult(
            success=success,
            issue_id=issue.id,
            ticket_number=issue.ticket_number,
            worker_id=worker.id if worker else None,
            worker_name=worker.name if worker else None,
            worker_phone=worker.phone if worker else None,
            worker_status=worker.status if worker else None,
            issue_status=issue.status,
            distance_km=log.calculated_distance_km if log else None,
            priority_score=log.priority_score if log else None,
            assigned_at=issue.assigned_at,
            message=message,
        )

    async def manual_dispatch_worker(
        self,
        session: AsyncSession,
        issue_id: int,
        worker_id: int,
        override_reason: Optional[str] = None,
    ) -> AssignmentResult:
        """Manually assign a specific worker to an issue using row-level locking."""
        now = datetime.now(timezone.utc)

        # Lock worker
        worker_stmt = select(Worker).where(Worker.id == worker_id).with_for_update()
        w_res = await session.execute(worker_stmt)
        worker = w_res.scalar_one_or_none()

        if not worker:
            return AssignmentResult(
                success=False,
                issue_id=issue_id,
                ticket_number="N/A",
                issue_status=IssueStatus.REPORTED,
                message=f"Worker with ID {worker_id} not found.",
            )

        # Lock issue
        issue_stmt = select(Issue).where(Issue.id == issue_id).with_for_update()
        i_res = await session.execute(issue_stmt)
        issue = i_res.scalar_one_or_none()

        if not issue:
            return AssignmentResult(
                success=False,
                issue_id=issue_id,
                ticket_number="N/A",
                issue_status=IssueStatus.REPORTED,
                message=f"Issue with ID {issue_id} not found.",
            )

        # Calculate distance
        i_lat, i_lon = spatial_service.extract_point_coordinates(issue.location)
        w_lat, w_lon = spatial_service.extract_point_coordinates(worker.location)
        dist_km = spatial_service.haversine_distance_km(i_lat, i_lon, w_lat, w_lon)

        # Transition statuses
        worker.status = WorkerStatus.DISPATCHED
        issue.assigned_worker_id = worker.id
        issue.status = IssueStatus.ASSIGNED
        issue.assigned_at = now

        # Create dispatch log
        log = DispatchLog(
            issue_id=issue.id,
            worker_id=worker.id,
            calculated_distance_km=dist_km,
            priority_score=100.0,
            dispatched_at=now,
            notes=f"Manual Override: {override_reason or 'Dispatcher manual assignment'}",
        )
        session.add(log)
        await session.commit()

        return AssignmentResult(
            success=True,
            issue_id=issue.id,
            ticket_number=issue.ticket_number,
            worker_id=worker.id,
            worker_name=worker.name,
            worker_phone=worker.phone,
            worker_status=worker.status,
            issue_status=issue.status,
            distance_km=dist_km,
            priority_score=100.0,
            assigned_at=issue.assigned_at,
            message=f"Worker '{worker.name}' manually dispatched to ticket {issue.ticket_number}.",
        )


# Singleton assignment service
assignment_service = AssignmentService()
