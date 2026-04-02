import pytest
import pytest_asyncio
from app.models.models import QuestionType, ScheduleMode, SessionStatus, SurveyStatus
from app.services.survey_service import SurveyService
from app.api.routers.schemas_survey import (
    SurveyTemplateCreate, QuestionCreate, ScheduleConfig, SubmitResponse
)

@pytest_asyncio.fixture
async def svc(db):
    return SurveyService(db)

@pytest_asyncio.fixture
async def template_data():
    return SurveyTemplateCreate(
        title="Ретроспектива",
        is_anonymous=True,
        questions=[
            QuestionCreate(order=1, text="Оцените неделю",
                           question_type=QuestionType.SCALE,
                           type_params={"min": 1, "max": 5}),
            QuestionCreate(order=2, text="Главные проблемы?",
                           question_type=QuestionType.OPEN_TEXT),
        ],
        schedule=ScheduleConfig(mode=ScheduleMode.WEEKLY, time="16:00", day_of_week=4),
    )

@pytest_asyncio.fixture
async def survey(svc, team, template_data):
    return await svc.create_survey(team.id, template_data)

class TestCreateSurvey:
    async def test_creates_template(self, survey):
        assert survey.id is not None
        assert survey.title == "Ретроспектива"
        assert survey.is_anonymous is True
        assert survey.status == SurveyStatus.ACTIVE

    async def test_creates_questions(self, survey):
        assert len(survey.questions) == 2
        assert sorted(q.order for q in survey.questions) == [1, 2]

    async def test_schedule_saved(self, survey):
        assert survey.schedule_mode == ScheduleMode.WEEKLY
        assert survey.schedule_time == "16:00"
        assert survey.schedule_day_of_week == 4

    async def test_archive(self, svc, survey):
        archived = await svc.archive_survey(survey.id)
        assert archived.status == SurveyStatus.ARCHIVED

class TestSession:
    async def test_start_creates_session(self, svc, survey):
        sess = await svc.start_session(survey.id)
        assert sess.id is not None
        assert sess.status == SessionStatus.IN_PROGRESS

    async def test_start_closes_previous_session(self, svc, survey):
        sess1 = await svc.start_session(survey.id)
        sess2 = await svc.start_session(survey.id)
        assert sess1.id != sess2.id
        assert sess1.status == SessionStatus.TIMED_OUT
        assert sess2.status == SessionStatus.IN_PROGRESS

    async def test_second_survey_fresh_start(self, svc, survey):
        sess1 = await svc.start_session(survey.id)
        q = survey.questions[0]
        data = SubmitResponse(question_id=q.id, numeric_value=4.0)
        await svc.submit_response(sess1.id, "user_key_1", data)

        sess2 = await svc.start_session(survey.id)

        resp = await svc.submit_response(sess2.id, "user_key_1", data)
        assert resp.id is not None

class TestAnonymity:
    async def test_anonymous_key_is_hash(self, svc):
        key = await svc.build_respondent_key(12345, 99, is_anonymous=True)
        assert len(key) == 64
        assert all(c in "0123456789abcdef" for c in key)

    async def test_named_key_is_telegram_id(self, svc):
        key = await svc.build_respondent_key(12345, 99, is_anonymous=False)
        assert key == "12345"

    async def test_different_sessions_different_keys(self, svc):
        k1 = await svc.build_respondent_key(42, 1, is_anonymous=True)
        k2 = await svc.build_respondent_key(42, 2, is_anonymous=True)
        assert k1 != k2

    async def test_anonymous_hides_identity(self, svc):
        tg_id = 98765432
        key = await svc.build_respondent_key(tg_id, 1, is_anonymous=True)
        assert str(tg_id) not in key

class TestSubmitResponse:
    async def test_submit_scale(self, svc, survey):
        sess = await svc.start_session(survey.id)
        q = next(q for q in survey.questions if q.question_type == QuestionType.SCALE)
        data = SubmitResponse(question_id=q.id, numeric_value=5.0)
        resp = await svc.submit_response(sess.id, "user_1", data)
        assert resp.numeric_value == 5.0

    async def test_submit_text(self, svc, survey):
        sess = await svc.start_session(survey.id)
        q = next(q for q in survey.questions if q.question_type == QuestionType.OPEN_TEXT)
        data = SubmitResponse(question_id=q.id, text_value="Всё хорошо")
        resp = await svc.submit_response(sess.id, "user_2", data)
        assert resp.text_value == "Всё хорошо"

    async def test_double_answer_raises(self, svc, survey):
        sess = await svc.start_session(survey.id)
        q = survey.questions[0]
        data = SubmitResponse(question_id=q.id, numeric_value=3.0)
        await svc.submit_response(sess.id, "user_3", data)
        with pytest.raises(ValueError, match="уже ответили"):
            await svc.submit_response(sess.id, "user_3", data)

    async def test_different_users_can_answer_same_question(self, svc, survey):
        sess = await svc.start_session(survey.id)
        q = survey.questions[0]
        data = SubmitResponse(question_id=q.id, numeric_value=4.0)
        r1 = await svc.submit_response(sess.id, "user_A", data)
        r2 = await svc.submit_response(sess.id, "user_B", data)
        assert r1.id != r2.id
