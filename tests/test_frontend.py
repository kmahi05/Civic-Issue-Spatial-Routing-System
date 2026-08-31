import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.core.config import settings


@pytest.mark.asyncio
async def test_frontend_html_index_serving():
    """Verify that accessing root with HTML header returns the Single Page Application."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/", headers={"Accept": "text/html"})
        assert response.status_code == 200
        content = response.text
        assert "CivicFlow AI" in content
        assert "Citizen Report" in content
        assert "Ops Command Map" in content
        assert "citizen-map" in content


@pytest.mark.asyncio
async def test_static_css_and_js_serving():
    """Verify static assets are properly mounted and served."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. CSS
        css_res = await client.get("/static/css/styles.css")
        assert css_res.status_code == 200
        assert "--bg-primary" in css_res.text or ":root" in css_res.text

        # 2. JS
        js_res = await client.get("/static/js/app.js")
        assert js_res.status_code == 200
        assert "citizenMap" in js_res.text or "API_BASE" in js_res.text


@pytest.mark.asyncio
async def test_api_info_endpoint():
    """Verify JSON metadata endpoint /api/v1/info."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/info")
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == settings.PROJECT_NAME
        assert data["status"] == "operational"
