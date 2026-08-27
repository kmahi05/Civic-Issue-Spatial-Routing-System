from datetime import datetime, timezone
from typing import List, Dict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.enums import IssueStatus, IssueSeverity, WorkerStatus
from app.models.department import Department
from app.models.worker import Worker
from app.models.issue import Issue
from app.schemas.analytics import (
    AnalyticsOverviewResponse,
    DepartmentMetric,
)


class AnalyticsService:
    async def get_overview(self, session: AsyncSession) -> AnalyticsOverviewResponse:
        """Compute operational analytics KPIs and department metrics."""
        now = datetime.now(timezone.utc)

        # 1. Fetch all departments
        dept_stmt = select(Department).order_by(Department.id.asc())
        dept_res = await session.execute(dept_stmt)
        departments = dept_res.scalars().all()

        # 2. Fetch all issues
        issue_stmt = select(Issue)
        issue_res = await session.execute(issue_stmt)
        issues = issue_res.scalars().all()

        # 3. Fetch all workers
        worker_stmt = select(Worker)
        worker_res = await session.execute(worker_stmt)
        workers = worker_res.scalars().all()

        # Status counts
        total_issues = len(issues)
        reported_count = sum(1 for i in issues if i.status == IssueStatus.REPORTED)
        assigned_count = sum(1 for i in issues if i.status == IssueStatus.ASSIGNED)
        in_progress_count = sum(1 for i in issues if i.status == IssueStatus.IN_PROGRESS)
        resolved_count = sum(1 for i in issues if i.status == IssueStatus.RESOLVED)
        critical_unresolved = sum(
            1 for i in issues if i.severity == IssueSeverity.CRITICAL and i.status != IssueStatus.RESOLVED
        )

        # Worker counts
        total_workers = len(workers)
        avail_workers = sum(1 for w in workers if w.status == WorkerStatus.AVAILABLE)
        disp_workers = sum(1 for w in workers if w.status == WorkerStatus.DISPATCHED)
        onsite_workers = sum(1 for w in workers if w.status == WorkerStatus.ON_SITE)
        offline_workers = sum(1 for w in workers if w.status == WorkerStatus.OFFLINE)

        # Average resolution duration
        resolved_durations = [
            (i.resolved_at - i.created_at).total_seconds() / 60.0
            for i in issues
            if i.status == IssueStatus.RESOLVED and i.resolved_at and i.created_at
        ]
        overall_avg_duration = (
            round(sum(resolved_durations) / len(resolved_durations), 1)
            if resolved_durations
            else 0.0
        )

        # Department metrics
        dept_metrics: List[DepartmentMetric] = []
        for d in departments:
            d_issues = [i for i in issues if i.department_id == d.id]
            d_workers = [w for w in workers if w.department_id == d.id]

            d_open = sum(1 for i in d_issues if i.status != IssueStatus.RESOLVED)
            d_resolved = sum(1 for i in d_issues if i.status == IssueStatus.RESOLVED)
            d_durations = [
                (i.resolved_at - i.created_at).total_seconds() / 60.0
                for i in d_issues
                if i.status == IssueStatus.RESOLVED and i.resolved_at and i.created_at
            ]
            d_avg_duration = (
                round(sum(d_durations) / len(d_durations), 1) if d_durations else 0.0
            )

            dept_metrics.append(
                DepartmentMetric(
                    department_id=d.id,
                    department_name=d.name,
                    department_code=d.code,
                    total_issues=len(d_issues),
                    open_issues=d_open,
                    resolved_issues=d_resolved,
                    total_workers=len(d_workers),
                    available_workers=sum(1 for w in d_workers if w.status == WorkerStatus.AVAILABLE),
                    dispatched_workers=sum(1 for w in d_workers if w.status == WorkerStatus.DISPATCHED),
                    avg_resolution_time_minutes=d_avg_duration,
                )
            )

        return AnalyticsOverviewResponse(
            total_issues=total_issues,
            reported_issues=reported_count,
            assigned_issues=assigned_count,
            in_progress_issues=in_progress_count,
            resolved_issues=resolved_count,
            critical_unresolved=critical_unresolved,
            total_workers=total_workers,
            available_workers=avail_workers,
            dispatched_workers=disp_workers,
            on_site_workers=onsite_workers,
            offline_workers=offline_workers,
            avg_resolution_time_minutes=overall_avg_duration,
            department_metrics=dept_metrics,
            timestamp=now,
        )


# Singleton analytics service
analytics_service = AnalyticsService()
