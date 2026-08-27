import pytest
from datetime import datetime, timezone, timedelta
from geoalchemy2.elements import WKTElement
from httpx import AsyncClient, ASGITransport

from app.main import app
from app.db.session import get_db
from app.models.enums import DepartmentType, IssueSeverity, IssueStatus, WorkerStatus
from app.models.department import Department
from app.models.worker import Worker
from app.models.issue import Issue
from app.services.analytics import analytics_service


@pytest.mark.asyncio
async def test_analytics_overview_endpoint():
    """Verify aggregated statistics, department breakdowns, and average resolution calculations."""
    dept1 = Department(id=1, name="Roadways & Infrastructure", code=DepartmentType.ROADWAYS, description="Roads")
    dept2 = Department(id=2, name="Water & Sewage Services", code=DepartmentType.WATER_SEWAGE, description="Water")

    now = datetime.now(timezone.utc)
    w1 = Worker(id=1, name="Worker A", department_id=1, status=WorkerStatus.AVAILABLE, location=WKTElement("SRID=4326;POINT(-73.98 40.75)", srid=4326))
    w2 = Worker(id=2, name="Worker B", department_id=2, status=WorkerStatus.DISPATCHED, location=WKTElement("SRID=4326;POINT(-73.98 40.75)", srid=4326))

    i1 = Issue(
        id=1,
        ticket_number="CIVIC-2026-0001",
        title="Pothole",
        raw_description="Desc",
        department_id=1,
        severity=IssueSeverity.HIGH,
        status=IssueStatus.RESOLVED,
        location=WKTElement("SRID=4326;POINT(-73.98 40.75)", srid=4326),
        created_at=now - timedelta(minutes=60),
        resolved_at=now - timedelta(minutes=20),  # 40 min duration
    )
    i2 = Issue(
        id=2,
        ticket_number="CIVIC-2026-0002",
        title="Burst Main",
        raw_description="Desc",
        department_id=2,
        severity=IssueSeverity.CRITICAL,
        status=IssueStatus.ASSIGNED,
        location=WKTElement("SRID=4326;POINT(-73.98 40.75)", srid=4326),
        created_at=now - timedelta(minutes=15),
    )

    class MockAsyncSession:
        async def execute(self, stmt):
            stmt_str = str(stmt)
            class R:
                def scalars(self):
                    class S:
                        def all(self):
                            if "departments" in stmt_str:
                                return [dept1, dept2]
                            if "workers" in stmt_str:
                                return [w1, w2]
                            if "issues" in stmt_str:
                                return [i1, i2]
                            return []
                    return S()
            return R()

    async def mock_get_db():
        yield MockAsyncSession()

    app.dependency_overrides[get_db] = mock_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/v1/analytics/overview")
        assert res.status_code == 200
        data = res.json()
        assert data["total_issues"] == 2
        assert data["resolved_issues"] == 1
        assert data["assigned_issues"] == 1
        assert data["critical_unresolved"] == 1
        assert data["total_workers"] == 2
        assert data["available_workers"] == 1
        assert data["dispatched_workers"] == 1
        assert data["avg_resolution_time_minutes"] == 40.0
        assert len(data["department_metrics"]) == 2

    app.dependency_overrides.clear()
