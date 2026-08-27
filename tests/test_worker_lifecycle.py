import pytest
from datetime import datetime, timezone, timedelta
from geoalchemy2.elements import WKTElement
from httpx import AsyncClient, ASGITransport

from app.main import app
from app.db.session import get_db
from app.models.enums import WorkerStatus, DepartmentType, IssueStatus, IssueSeverity
from app.models.department import Department
from app.models.worker import Worker
from app.models.issue import Issue
from app.services.worker import worker_service
from app.services.issue import issue_service


@pytest.mark.asyncio
async def test_worker_crud_and_location_ping():
    """Test worker creation, GPS coordinate updates, and status toggling."""
    dept = Department(id=1, name="Roadways & Infrastructure", code=DepartmentType.ROADWAYS, description="Roads")
    worker = Worker(
        id=25,
        name="Field Specialist Elena",
        phone="555-0250",
        department_id=1,
        status=WorkerStatus.AVAILABLE,
        location=WKTElement("SRID=4326;POINT(-73.980000 40.750000)", srid=4326),
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    worker.department = dept
    worker.assigned_issues = []

    class MockAsyncSession:
        async def execute(self, stmt):
            class R:
                def scalar_one_or_none(self):
                    return worker
                def scalars(self):
                    class S:
                        def all(self):
                            return [worker]
                    return S()
            return R()

        def add(self, obj):
            obj.id = 25
            obj.department = dept
            obj.assigned_issues = []

        async def commit(self):
            pass

    async def mock_get_db():
        yield MockAsyncSession()

    app.dependency_overrides[get_db] = mock_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Update location ping
        loc_res = await client.patch(
            "/api/v1/workers/25/location",
            json={"latitude": 40.7588, "longitude": -73.9851},
        )
        assert loc_res.status_code == 200
        loc_data = loc_res.json()
        assert loc_data["id"] == 25
        assert round(loc_data["latitude"], 4) == 40.7588

        # 2. Update status
        stat_res = await client.patch(
            "/api/v1/workers/25/status",
            json={"status": "on_site"},
        )
        assert stat_res.status_code == 200
        stat_data = stat_res.json()
        assert stat_data["status"] == "on_site"

        # 3. List workers
        list_res = await client.get("/api/v1/workers?status=on_site")
        assert list_res.status_code == 200
        list_data = list_res.json()
        assert list_data["total"] == 1
        assert list_data["workers"][0]["name"] == "Field Specialist Elena"

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_issue_resolution_releases_worker():
    """Test POST /api/v1/issues/{id}/resolve marks ticket resolved and frees the assigned worker."""
    worker = Worker(
        id=7,
        name="Officer Dave",
        phone="555-0070",
        department_id=1,
        status=WorkerStatus.DISPATCHED,
        location=WKTElement("SRID=4326;POINT(-73.98 40.75)", srid=4326),
    )
    issue = Issue(
        id=15,
        ticket_number="CIVIC-2026-0015",
        title="Open Pothole",
        raw_description="Deep pothole",
        department_id=1,
        severity=IssueSeverity.HIGH,
        status=IssueStatus.ASSIGNED,
        assigned_worker_id=7,
        location=WKTElement("SRID=4326;POINT(-73.98 40.75)", srid=4326),
        created_at=datetime.now(timezone.utc) - timedelta(minutes=45),
    )
    issue.assigned_worker = worker

    class MockAsyncSession:
        async def execute(self, stmt):
            stmt_str = str(stmt)
            class R:
                def scalar_one_or_none(self):
                    if "workers" in stmt_str:
                        return worker
                    return issue
            return R()

        async def commit(self):
            pass

    async def mock_get_db():
        yield MockAsyncSession()

    app.dependency_overrides[get_db] = mock_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "resolution_notes": "Pothole filled with hot asphalt and compacted.",
            "free_worker": True,
        }
        res = await client.post("/api/v1/issues/15/resolve", json=payload)
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert data["issue_id"] == 15
        assert data["status"] == "resolved"
        assert data["resolution_duration_minutes"] >= 40.0
        assert data["worker_id"] == 7
        assert data["worker_status"] == "available"
        assert worker.status == WorkerStatus.AVAILABLE

    app.dependency_overrides.clear()
