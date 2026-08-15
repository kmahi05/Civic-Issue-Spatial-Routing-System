import pytest
from geoalchemy2.elements import WKTElement
from shapely.geometry import Point
from httpx import AsyncClient, ASGITransport

from app.main import app
from app.db.session import get_db
from app.models.enums import WorkerStatus
from app.models.worker import Worker
from app.services.spatial import SpatialService, spatial_service
from app.schemas.spatial import Coordinate, WorkerCandidate, SpatialQueryRequest


def test_haversine_known_landmarks():
    """Verify Haversine formula calculation against known NYC landmarks."""
    # Times Square (40.7580, -73.9855) -> Empire State Building (40.7484, -73.9857) ~ 1.07 km
    times_square = (40.7580, -73.9855)
    empire_state = (40.7484, -73.9857)

    dist = spatial_service.haversine_distance_km(
        times_square[0], times_square[1], empire_state[0], empire_state[1]
    )
    assert 0.95 <= dist <= 1.20

    # Self-distance
    assert spatial_service.haversine_distance_km(40.7580, -73.9855, 40.7580, -73.9855) == 0.0


def test_build_point_wkt_and_coordinate_extraction():
    """Verify PostGIS point formatting and coordinate extraction."""
    lat, lon = 40.752700, -73.977200
    wkt = spatial_service.build_point_wkt(lon, lat)
    assert wkt.srid == 4326
    assert "POINT(-73.977200 40.752700)" in wkt.data

    ext_lat, ext_lon = spatial_service.extract_point_coordinates(wkt)
    assert round(ext_lat, 4) == round(lat, 4)
    assert round(ext_lon, 4) == round(lon, 4)

    # Shapely Point extraction
    shapely_pt = Point(lon, lat)
    s_lat, s_lon = spatial_service.extract_point_coordinates(shapely_pt)
    assert round(s_lat, 4) == round(lat, 4)
    assert round(s_lon, 4) == round(lon, 4)


@pytest.mark.asyncio
async def test_find_candidate_workers_logic():
    """Verify spatial query result transformation into WorkerCandidate schemas."""
    # Mock Worker and distance
    w1 = Worker(
        id=10,
        name="Officer Alice",
        phone="555-0101",
        department_id=1,
        status=WorkerStatus.AVAILABLE,
        location=WKTElement("SRID=4326;POINT(-73.985130 40.748817)", srid=4326),
    )
    w2 = Worker(
        id=11,
        name="Officer Bob",
        phone="555-0102",
        department_id=1,
        status=WorkerStatus.AVAILABLE,
        location=WKTElement("SRID=4326;POINT(-73.990000 40.750000)", srid=4326),
    )

    class MockResult:
        def all(self):
            return [(w1, 1.250), (w2, 2.450)]

    class MockAsyncSession:
        async def execute(self, stmt):
            return MockResult()

    candidates = await spatial_service.find_candidate_workers(
        session=MockAsyncSession(),
        incident_lat=40.7580,
        incident_lon=-73.9855,
        department_id=1,
        radius_km=5.0,
    )

    assert len(candidates) == 2
    assert candidates[0].worker_id == 10
    assert candidates[0].distance_km == 1.25
    assert candidates[1].worker_id == 11
    assert candidates[1].distance_km == 2.45


@pytest.mark.asyncio
async def test_spatial_candidates_api_endpoint():
    """Test POST /api/v1/spatial/candidates endpoint."""
    w1 = Worker(
        id=1,
        name="Field Tech Carlos",
        phone="555-0199",
        department_id=2,
        status=WorkerStatus.AVAILABLE,
        location=WKTElement("SRID=4326;POINT(-73.980000 40.750000)", srid=4326),
    )

    class MockResult:
        def all(self):
            return [(w1, 0.85)]

    class MockAsyncSession:
        async def execute(self, stmt):
            return MockResult()

    async def mock_get_db():
        yield MockAsyncSession()

    app.dependency_overrides[get_db] = mock_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "latitude": 40.7520,
            "longitude": -73.9810,
            "department_id": 2,
            "radius_km": 10.0,
        }
        response = await client.post("/api/v1/spatial/candidates", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["total_candidates"] == 1
        assert data["department_id"] == 2
        assert len(data["candidates"]) == 1
        assert data["candidates"][0]["name"] == "Field Tech Carlos"
        assert data["candidates"][0]["distance_km"] == 0.85

    app.dependency_overrides.clear()
