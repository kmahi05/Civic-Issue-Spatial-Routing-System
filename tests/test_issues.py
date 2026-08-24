import pytest
from datetime import datetime, timezone
from geoalchemy2.elements import WKTElement
from httpx import AsyncClient, ASGITransport

from app.main import app
from app.db.session import get_db
from app.models.enums import DepartmentType, IssueSeverity, IssueStatus, WorkerStatus
from app.models.department import Department
from app.models.worker import Worker
from app.models.issue import Issue
from app.models.dispatch_log import DispatchLog
from app.schemas.issue import IssueCreateRequest, IssueResponse


@pytest.mark.asyncio
async def test_create_and_dispatch_issue_pipeline():
    """Verify full reporting pipeline: Ingestion -> AI Triage -> PostGIS Search -> Algorithmic Dispatch."""
    dept = Department(id=1, name="Roadways & Infrastructure", code=DepartmentType.ROADWAYS, description="Roads")
    worker = Worker(
        id=10,
        name="Officer Marcus",
        phone="555-0150",
        department_id=1,
        status=WorkerStatus.AVAILABLE,
        location=WKTElement("SRID=4326;POINT(-73.985000 40.750000)", srid=4326),
    )

    created_issues = []
    created_logs = []

    class MockAsyncSession:
        async def execute(self, stmt):
            stmt_str = str(stmt)
            class R:
                def scalar_one_or_none(self):
                    if "departments" in stmt_str:
                        return dept
                    if "workers" in stmt_str and ("FOR UPDATE" in stmt_str or "workers.id" in stmt_str):
                        return worker
                    if "issues" in stmt_str and created_issues:
                        iss = created_issues[-1]
                        iss.department = dept
                        if iss.assigned_worker_id == worker.id:
                            iss.assigned_worker = worker
                        return iss
                    return None

                def all(self):
                    if "ST_DWithin" in stmt_str or "distance_km" in stmt_str:
                        return [(worker, 0.45)]
                    return []

                def scalar(self):
                    return 1

                def scalars(self):
                    class S:
                        def all(self):
                            return created_issues
                    return S()
            return R()

        def add(self, obj):
            if isinstance(obj, Issue):
                obj.id = 999
                obj.department = dept
                created_issues.append(obj)
            elif isinstance(obj, DispatchLog):
                created_logs.append(obj)

        async def flush(self):
            if created_issues:
                created_issues[-1].id = 999
                created_issues[-1].department = dept

        async def commit(self):
            if created_issues and created_issues[-1].assigned_worker_id == worker.id:
                created_issues[-1].assigned_worker = worker

    async def mock_get_db():
        yield MockAsyncSession()

    app.dependency_overrides[get_db] = mock_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "description": "Massive deep pothole on 8th Ave and 23rd St blew my tire and rim.",
            "latitude": 40.7445,
            "longitude": -73.9985,
            "address_text": "8th Ave & W 23rd St, NYC",
            "citizen_contact": "driver@example.com",
        }
        response = await client.post("/api/v1/issues/report", json=payload)
        assert response.status_code == 201
        data = response.json()
        assert data["id"] == 999
        assert "CIVIC-" in data["ticket_number"]
        assert data["department_code"] == "roadways"
        assert data["severity"] in ["high", "critical"]
        assert data["status"] == "assigned"
        assert data["assigned_worker"] is not None
        assert data["assigned_worker"]["worker_id"] == 10
        assert data["assigned_worker"]["name"] == "Officer Marcus"

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_get_issue_by_ticket_and_id():
    """Test GET /api/v1/issues/{identifier} with numeric ID and ticket number."""
    issue = Issue(
        id=42,
        ticket_number="CIVIC-2026-4242",
        title="Fallen Wire",
        raw_description="Overhead line sparking on ground",
        department_id=4,
        severity=IssueSeverity.CRITICAL,
        status=IssueStatus.ASSIGNED,
        location=WKTElement("SRID=4326;POINT(-73.98 40.75)", srid=4326),
        triage_confidence=0.95,
        created_at=datetime.now(timezone.utc),
    )

    class MockAsyncSession:
        async def execute(self, stmt):
            class R:
                def scalar_one_or_none(self):
                    params = stmt.compile().params
                    vals = list(params.values())
                    if 42 in vals or "CIVIC-2026-4242" in vals:
                        return issue
                    return None
            return R()

    async def mock_get_db():
        yield MockAsyncSession()

    app.dependency_overrides[get_db] = mock_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Fetch by numeric ID
        res1 = await client.get("/api/v1/issues/42")
        assert res1.status_code == 200
        data1 = res1.json()
        assert data1["ticket_number"] == "CIVIC-2026-4242"
        assert data1["severity"] == "critical"

        # 2. Fetch by ticket string
        res2 = await client.get("/api/v1/issues/CIVIC-2026-4242")
        assert res2.status_code == 200
        data2 = res2.json()
        assert data2["id"] == 42

        # 3. Non-existent identifier -> 404
        res3 = await client.get("/api/v1/issues/NONEXISTENT-9999")
        assert res3.status_code == 404

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_list_issues_endpoint():
    """Test GET /api/v1/issues endpoint with pagination."""
    issue1 = Issue(
        id=1,
        ticket_number="CIVIC-2026-0001",
        title="Sinkhole on Broadway",
        raw_description="Sinkhole collapse",
        department_id=1,
        severity=IssueSeverity.CRITICAL,
        status=IssueStatus.REPORTED,
        location=WKTElement("SRID=4326;POINT(-73.98 40.75)", srid=4326),
        triage_confidence=0.98,
        created_at=datetime.now(timezone.utc),
    )

    class MockAsyncSession:
        async def execute(self, stmt):
            class R:
                def scalar(self):
                    return 1
                def scalars(self):
                    class S:
                        def all(self):
                            return [issue1]
                    return S()
            return R()

    async def mock_get_db():
        yield MockAsyncSession()

    app.dependency_overrides[get_db] = mock_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/v1/issues?page=1&page_size=10&severity=critical")
        assert res.status_code == 200
        data = res.json()
        assert data["total"] == 1
        assert data["page"] == 1
        assert len(data["issues"]) == 1
        assert data["issues"][0]["ticket_number"] == "CIVIC-2026-0001"

    app.dependency_overrides.clear()
