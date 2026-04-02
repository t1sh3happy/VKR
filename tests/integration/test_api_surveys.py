import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from unittest.mock import patch

from app.api.app import create_app
from app.core.security import create_access_token

@pytest.fixture(scope="module")
def app():
    return create_app()

def make_token(telegram_id: int) -> str:
    return create_access_token({"sub": str(telegram_id)})

class TestHealthEndpoint:
    async def test_health_returns_ok(self, app):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

class TestSurveyEndpoints:
    async def test_create_survey_requires_auth(self, app):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.post("/api/surveys/", json={})
        assert resp.status_code == 403

    async def test_create_survey_requires_admin(self, app, db_session, member_user):
        token = make_token(member_user.telegram_id)
        with patch("app.api.deps.get_async_session", return_value=db_session):
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test",
                headers={"Authorization": f"Bearer {token}"},
            ) as client:
                resp = await client.post("/api/surveys/", json={
                    "title": "Test",
                    "is_anonymous": True,
                    "questions": [{"order": 1, "text": "Q?",
                                   "question_type": "scale",
                                   "type_params": {"min": 1, "max": 5}}],
                    "schedule": {"mode": "weekly", "time": "16:00", "day_of_week": 4},
                })
        assert resp.status_code == 403

    async def test_create_survey_as_admin(self, app, db_session, admin_user):
        token = make_token(admin_user.telegram_id)
        with patch("app.api.deps.get_async_session", return_value=db_session):
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test",
                headers={"Authorization": f"Bearer {token}"},
            ) as client:
                resp = await client.post("/api/surveys/", json={
                    "title": "Ретроспектива",
                    "is_anonymous": True,
                    "questions": [
                        {"order": 1, "text": "Как прошла неделя?",
                         "question_type": "scale",
                         "type_params": {"min": 1, "max": 5}},
                    ],
                    "schedule": {"mode": "weekly", "time": "16:00", "day_of_week": 4},
                })
        assert resp.status_code == 201
        data = resp.json()
        assert data["title"] == "Ретроспектива"
        assert len(data["questions"]) == 1
