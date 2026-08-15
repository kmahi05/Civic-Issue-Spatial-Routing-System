import pytest
from httpx import AsyncClient, ASGITransport

from app.main import app
from app.models.enums import IssueSeverity, WorkerStatus
from app.schemas.spatial import WorkerCandidate
from app.schemas.optimizer import OptimizationWeights, RankedWorkerCandidate
from app.services.optimizer import DispatchOptimizer, dispatch_optimizer


def make_candidate(worker_id: int, name: str, dist_km: float) -> WorkerCandidate:
    return WorkerCandidate(
        worker_id=worker_id,
        name=name,
        phone=f"555-{worker_id:04d}",
        department_id=1,
        status=WorkerStatus.AVAILABLE,
        latitude=40.7500,
        longitude=-73.9800,
        distance_km=dist_km,
    )


def test_closer_candidate_wins_on_same_severity():
    """For an incident with given severity, the closer worker must receive a higher score and rank 1."""
    c1 = make_candidate(1, "Alice (Close)", 0.8)
    c2 = make_candidate(2, "Bob (Far)", 4.5)

    optimizer = DispatchOptimizer()
    result = optimizer.rank_candidates(
        candidates=[c2, c1],  # intentionally pass in reversed order
        severity=IssueSeverity.HIGH,
        confidence=0.95,
    )

    assert result.dispatch_recommended is True
    assert result.total_evaluated == 2
    assert result.best_candidate is not None
    assert result.best_candidate.worker.worker_id == 1
    assert result.best_candidate.rank == 1
    assert result.all_ranked_candidates[0].composite_score > result.all_ranked_candidates[1].composite_score


def test_emergency_evacuation_bonus():
    """Verify that emergency evacuation bonus increases composite scores."""
    c1 = make_candidate(1, "Officer Dave", 2.0)

    optimizer = DispatchOptimizer()
    res_normal = optimizer.rank_candidates(
        candidates=[c1],
        severity=IssueSeverity.CRITICAL,
        requires_immediate_evacuation=False,
    )
    res_emergency = optimizer.rank_candidates(
        candidates=[c1],
        severity=IssueSeverity.CRITICAL,
        requires_immediate_evacuation=True,
    )

    score_diff = res_emergency.best_candidate.composite_score - res_normal.best_candidate.composite_score
    assert score_diff == 25.0


def test_empty_candidates_handling():
    """Verify graceful handling when no candidates are found."""
    optimizer = DispatchOptimizer()
    result = optimizer.rank_candidates(
        candidates=[],
        severity=IssueSeverity.CRITICAL,
    )
    assert result.dispatch_recommended is False
    assert result.best_candidate is None
    assert result.total_evaluated == 0
    assert "No available" in result.optimization_summary


def test_custom_weight_decay_and_tiebreaking():
    """Verify custom distance decay and distance tiebreaking."""
    c1 = make_candidate(1, "Officer Fast", 1.2)
    c2 = make_candidate(2, "Officer Slow", 3.4)

    # 0 distance penalty -> identical scores -> tiebreak by distance
    weights = OptimizationWeights(severity_weight=1.0, distance_decay_factor=0.0, emergency_bonus=0.0)
    optimizer = DispatchOptimizer(default_weights=weights)
    result = optimizer.rank_candidates(
        candidates=[c2, c1],
        severity=IssueSeverity.MEDIUM,
        weights=weights,
    )

    assert result.best_candidate.worker.worker_id == 1
    assert result.all_ranked_candidates[0].composite_score == result.all_ranked_candidates[1].composite_score


@pytest.mark.asyncio
async def test_optimizer_rank_api_endpoint():
    """Test POST /api/v1/optimizer/rank endpoint with explicit candidate list."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "incident_latitude": 40.7580,
            "incident_longitude": -73.9855,
            "department_id": 1,
            "severity": "critical",
            "requires_immediate_evacuation": True,
            "confidence": 0.98,
            "candidates": [
                {
                    "worker_id": 101,
                    "name": "Responder Mike",
                    "phone": "555-1010",
                    "department_id": 1,
                    "status": "available",
                    "latitude": 40.7550,
                    "longitude": -73.9820,
                    "distance_km": 0.65,
                },
                {
                    "worker_id": 102,
                    "name": "Responder Sarah",
                    "phone": "555-1020",
                    "department_id": 1,
                    "status": "available",
                    "latitude": 40.7300,
                    "longitude": -73.9900,
                    "distance_km": 3.20,
                },
            ],
        }
        response = await client.post("/api/v1/optimizer/rank", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["dispatch_recommended"] is True
        assert data["total_evaluated"] == 2
        assert data["best_candidate"]["worker"]["worker_id"] == 101
        assert data["best_candidate"]["distance_km"] == 0.65
        assert data["best_candidate"]["urgency_bonus"] == 25.0
