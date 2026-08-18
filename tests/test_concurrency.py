import pytest
from datetime import datetime, timezone
from geoalchemy2.elements import WKTElement
from httpx import AsyncClient, ASGITransport

from app.main import app
from app.db.session import get_db
from app.models.enums import WorkerStatus, IssueStatus, IssueSeverity, DepartmentType
from app.models.worker import Worker
from app.models.issue import Issue
from app.schemas.spatial import WorkerCandidate
from app.schemas.optimizer import RankedWorkerCandidate
from app.services.assignment import AssignmentService, assignment_service


def make_ranked_candidate(worker_id: int, name: str, rank: int, dist_km: float) -> RankedWorkerCandidate:
    candidate = WorkerCandidate(
        worker_id=worker_id,
        name=name,
        phone="555-0100",
        department_id=1,
        status=WorkerStatus.AVAILABLE,
        latitude=40.7500,
        longitude=-73.9800,
        distance_km=dist_km,
    )
    return RankedWorkerCandidate(
        worker=candidate,
        rank=rank,
        distance_km=dist_km,
        severity_score=75.0,
        distance_penalty=dist_km * 3.5,
        urgency_bonus=0.0,
        composite_score=round(75.0 - (dist_km * 3.5), 2),
    )


@pytest.mark.asyncio
async def test_atomic_assign_worker_state_transitions():
    """Verify state transitions and dispatch log creation during atomic assignment."""
    w1 = Worker(
        id=1,
        name="Officer Alice",
        phone="555-0101",
        department_id=1,
        status=WorkerStatus.AVAILABLE,
        location=WKTElement("SRID=4326;POINT(-73.985130 40.748817)", srid=4326),
    )
    issue = Issue(
        id=101,
        ticket_number="CIVIC-2026-0101",
        title="Pothole on Main",
        raw_description="Deep pothole",
        department_id=1,
        severity=IssueSeverity.HIGH,
        status=IssueStatus.REPORTED,
        location=WKTElement("SRID=4326;POINT(-73.985500 40.748400)", srid=4326),
    )

    added_logs = []

    class MockResult:
        def scalar_one_or_none(self):
            return w1

    class MockAsyncSession:
        async def execute(self, stmt):
            return MockResult()

        def add(self, obj):
            added_logs.append(obj)

    session = MockAsyncSession()
    candidates = [make_ranked_candidate(1, "Officer Alice", 1, 0.8)]

    service = AssignmentService()
    success, worker, log, msg = await service.atomic_assign_worker(
        session=session,
        issue=issue,
        ranked_candidates=candidates,
    )

    assert success is True
    assert worker.status == WorkerStatus.DISPATCHED
    assert issue.status == IssueStatus.ASSIGNED
    assert issue.assigned_worker_id == 1
    assert issue.assigned_at is not None
    assert len(added_logs) == 1
    assert added_logs[0].issue_id == 101
    assert added_logs[0].worker_id == 1


@pytest.mark.asyncio
async def test_concurrency_race_condition_fallback():
    """Simulate 2 concurrent requests competing for Worker 1; second request gracefully claims Worker 2."""
    # Shared worker pool
    w1 = Worker(id=1, name="Worker 1 (Prime)", department_id=1, status=WorkerStatus.AVAILABLE, location=WKTElement("SRID=4326;POINT(-73.98 40.75)", srid=4326))
    w2 = Worker(id=2, name="Worker 2 (Backup)", department_id=1, status=WorkerStatus.AVAILABLE, location=WKTElement("SRID=4326;POINT(-73.99 40.76)", srid=4326))

    issue_A = Issue(id=201, ticket_number="CIVIC-2026-0201", title="Incident A", raw_description="Desc", department_id=1, severity=IssueSeverity.CRITICAL, status=IssueStatus.REPORTED, location=WKTElement("SRID=4326;POINT(-73.98 40.75)", srid=4326))
    issue_B = Issue(id=202, ticket_number="CIVIC-2026-0202", title="Incident B", raw_description="Desc", department_id=1, severity=IssueSeverity.HIGH, status=IssueStatus.REPORTED, location=WKTElement("SRID=4326;POINT(-73.98 40.75)", srid=4326))

    workers_db = {1: w1, 2: w2}

    class MockAsyncSession:
        def __init__(self):
            self.logs = []

        async def execute(self, stmt):
            class MockResult:
                def __init__(self, obj):
                    self.obj = obj
                def scalar_one_or_none(self):
                    return self.obj

            # Check which worker is being queried
            # Look for worker ID in string representation or params
            stmt_str = str(stmt)
            if "workers.id = 1" in stmt_str or "workers.id = :id_1" in stmt_str or "workers.id = :pk_1" in stmt_str or "id = 1" in stmt_str:
                return MockResult(workers_db[1])
            elif "2" in stmt_str:
                return MockResult(workers_db[2])
            # Default to checking candidate ID in iteration
            return MockResult(None)

        def add(self, obj):
            self.logs.append(obj)

    # Candidate ranked list identical for both incidents: [Worker 1 (Rank 1), Worker 2 (Rank 2)]
    cand1 = make_ranked_candidate(1, "Worker 1 (Prime)", 1, 0.5)
    cand2 = make_ranked_candidate(2, "Worker 2 (Backup)", 2, 2.1)
    ranked_pool = [cand1, cand2]

    service = AssignmentService()

    # --- Step 1: Incident A is processed and claims Worker 1 ---
    session_A = MockAsyncSession()
    # Mock session_A's execute to return w1 for id 1
    async def exec_A(stmt):
        class R:
            def scalar_one_or_none(self):
                # If query is for worker 1
                return w1
        return R()
    session_A.execute = exec_A

    success_A, assigned_A, log_A, msg_A = await service.atomic_assign_worker(
        session=session_A,
        issue=issue_A,
        ranked_candidates=ranked_pool,
    )

    assert success_A is True
    assert assigned_A.id == 1
    assert w1.status == WorkerStatus.DISPATCHED  # Worker 1 is now DISPATCHED

    # --- Step 2: Incident B runs concurrently with the same candidate pool ---
    # Worker 1 is now DISPATCHED, so when locked, it's not AVAILABLE.
    # The service must automatically fall back to Worker 2.
    session_B = MockAsyncSession()
    async def exec_B(stmt):
        class R:
            def __init__(self, target):
                self.target = target
            def scalar_one_or_none(self):
                return self.target

        params = stmt.compile().params
        # Get the actual bound parameter value for worker id
        queried_id = None
        for val in params.values():
            if isinstance(val, int) and val in workers_db:
                queried_id = val
                break

        if queried_id == 1:
            return R(w1)  # w1 status is DISPATCHED
        elif queried_id == 2:
            return R(w2)  # w2 status is AVAILABLE
        return R(w2)

    session_B.execute = exec_B

    success_B, assigned_B, log_B, msg_B = await service.atomic_assign_worker(
        session=session_B,
        issue=issue_B,
        ranked_candidates=ranked_pool,
    )

    assert success_B is True
    assert assigned_B.id == 2  # Gracefully fell back to Worker 2!
    assert w2.status == WorkerStatus.DISPATCHED
    assert issue_A.assigned_worker_id == 1
    assert issue_B.assigned_worker_id == 2
    # Zero double-booking occurred!


@pytest.mark.asyncio
async def test_manual_dispatch_endpoint():
    """Test manual dispatch API endpoint."""
    w1 = Worker(
        id=5,
        name="Field Specialist Dana",
        department_id=3,
        status=WorkerStatus.AVAILABLE,
        location=WKTElement("SRID=4326;POINT(-73.98 40.75)", srid=4326),
    )
    issue = Issue(
        id=50,
        ticket_number="CIVIC-2026-0050",
        title="Water leak",
        raw_description="Pipe dripping",
        department_id=3,
        severity=IssueSeverity.LOW,
        status=IssueStatus.REPORTED,
        location=WKTElement("SRID=4326;POINT(-73.98 40.75)", srid=4326),
    )

    class MockAsyncSession:
        async def execute(self, stmt):
            class R:
                def scalar_one_or_none(self):
                    stmt_str = str(stmt)
                    if "workers" in stmt_str:
                        return w1
                    return issue
            return R()

        def add(self, obj):
            pass

        async def commit(self):
            pass

    async def mock_get_db():
        yield MockAsyncSession()

    app.dependency_overrides[get_db] = mock_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "worker_id": 5,
            "override_reason": "Emergency priority reassignment by supervisor",
        }
        response = await client.post("/api/v1/assignment/50/manual-dispatch", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["worker_id"] == 5
        assert data["worker_name"] == "Field Specialist Dana"
        assert data["issue_status"] == "assigned"

    app.dependency_overrides.clear()
