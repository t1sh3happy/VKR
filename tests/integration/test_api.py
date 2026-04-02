import pytest
from httpx import AsyncClient, ASGITransport
from unittest.mock import patch, AsyncMock

from app.api.app import create_app
from app.core.security import create_access_token

def token(telegram_id: int) -> str:
    return create_access_token({"sub": str(telegram_id)})

@pytest.fixture(scope="module")
def app():
    return create_app()

async def test_health(app):
    async with AsyncClient(transport=ASGITransport(app=app),
                           base_url="http://test") as c:
        r = await c.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

async def test_survey_requires_auth(app):
    async with AsyncClient(transport=ASGITransport(app=app),
                           base_url="http://test") as c:
        r = await c.post("/api/surveys/", json={})
    assert r.status_code == 403

async def test_incident_requires_auth(app):
    async with AsyncClient(transport=ASGITransport(app=app),
                           base_url="http://test") as c:
        r = await c.post("/api/incidents/", json={})
    assert r.status_code == 403

async def test_analytics_requires_auth(app):
    async with AsyncClient(transport=ASGITransport(app=app),
                           base_url="http://test") as c:
        r = await c.get("/api/analytics/sessions/1")
    assert r.status_code == 403
