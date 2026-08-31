import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.core.config import settings
from app.db.session import get_db


@pytest.mark.asyncio
async def test_root_endpoint():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/", headers={"Accept": "application/json"})
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == settings.PROJECT_NAME
        assert data["version"] == settings.VERSION
        assert data["status"] == "operational"
        assert data["docs_url"] == "/docs"


@pytest.mark.asyncio
async def test_health_endpoint_with_mocked_db():
    class MockResult:
        def scalar(self):
            return "3.4.0 USE_GEOS=1 USE_PROJ=1 USE_STATS=1"

    class MockAsyncSession:
        async def execute(self, query):
            return MockResult()

    async def mock_get_db():
        yield MockAsyncSession()

    app.dependency_overrides[get_db] = mock_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(f"{settings.API_V1_STR}/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["app_name"] == settings.PROJECT_NAME
        assert "PostGIS 3.4.0" in data["database_status"]

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_health_endpoint_db_failure_graceful():
    class FailingAsyncSession:
        async def execute(self, query):
            raise ConnectionRefusedError("Connection to PostGIS failed")

    async def mock_failing_get_db():
        yield FailingAsyncSession()

    app.dependency_overrides[get_db] = mock_failing_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(f"{settings.API_V1_STR}/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "degraded"
        assert "unreachable" in data["database_status"]

    app.dependency_overrides.clear()


def test_settings_loaded():
    assert settings.PROJECT_NAME == "Civic Issue Spatial Routing System"
    assert settings.API_V1_STR == "/api/v1"
    assert settings.GEO_SRID == 4326
    assert settings.DEFAULT_SEARCH_RADIUS_KM == 15.0
