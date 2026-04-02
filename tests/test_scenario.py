from __future__ import annotations

import asyncio
import json
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from unittest.mock import AsyncMock, MagicMock, patch

from app.db.session import Base
from app.models.models import (
    QuestionType, ScheduleMode, SessionStatus,
    IncidentStatus, IncidentPriority, RotationAlgorithm, UserRole,
)

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"

@pytest.fixture(scope="module")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()

@pytest_asyncio.fixture(scope="module")
async def db_engine():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()

@pytest_asyncio.fixture(scope="module")
async def db(db_engine):
    factory = async_sessionmaker(db_engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as session:
        yield session

class TestScenario1_TeamSetup:

    async def test_01_admin_creates_team(self, db):
        from app.services.team_service import TeamService
        svc = TeamService(db)

        team, admin = await svc.create_team(
            name="Backend Team",
            admin_telegram_id=10001,
            admin_name="Алексей Иванов",
        )

        assert team.id is not None
        assert team.name == "Backend Team"
        assert team.invite_code is not None
        assert len(team.invite_code) == 8

        TestScenario1_TeamSetup.team_id   = team.id
        TestScenario1_TeamSetup.invite    = team.invite_code
        TestScenario1_TeamSetup.admin_id  = admin.id
        TestScenario1_TeamSetup.admin_tg  = 10001

        print(f"\n✅ Команда создана: «{team.name}» (код: {team.invite_code})")

    async def test_02_member1_joins_by_code(self, db):
        from app.services.team_service import TeamService
        svc = TeamService(db)
        result = await svc.join_by_code(
            code=TestScenario1_TeamSetup.invite,
            telegram_id=10002,
            full_name="Мария Петрова",
        )
        assert result is not None
        user, team = result
        assert team.id == TestScenario1_TeamSetup.team_id
        assert user.role == UserRole.MEMBER
        TestScenario1_TeamSetup.member1_id = user.id
        TestScenario1_TeamSetup.member1_tg = 10002
        print(f"✅ Участник 1 вошёл: Мария Петрова")

    async def test_03_member2_joins_by_code(self, db):
        from app.services.team_service import TeamService
        svc = TeamService(db)
        result = await svc.join_by_code(
            code=TestScenario1_TeamSetup.invite,
            telegram_id=10003,
            full_name="Сергей Сидоров",
        )
        assert result is not None
        user, _ = result
        TestScenario1_TeamSetup.member2_id = user.id
        TestScenario1_TeamSetup.member2_tg = 10003
        print(f"✅ Участник 2 вошёл: Сергей Сидоров")

    async def test_04_wrong_code_rejected(self, db):
        from app.services.team_service import TeamService
        svc = TeamService(db)
        result = await svc.join_by_code("INVALID1", 99999, "Хакер")
        assert result is None
        print("✅ Неверный код отклонён")

    async def test_05_team_has_3_members(self, db):
        from app.services.team_service import TeamService
        svc = TeamService(db)
        members = await svc.get_members(TestScenario1_TeamSetup.team_id)
        assert len(members) == 3
        roles = {m.role for m in members}
        assert UserRole.ADMIN in roles
        assert UserRole.MEMBER in roles
        print(f"✅ Команда сформирована: {len(members)} человека")

class TestScenario2_Survey:

    async def test_06_admin_creates_survey(self, db):
        from app.services.survey_service import SurveyService
        from app.api.routers.schemas_survey import (
            SurveyTemplateCreate, QuestionCreate, ScheduleConfig
        )
        svc = SurveyService(db)
        data = SurveyTemplateCreate(
            title="Ретроспектива недели",
            is_anonymous=True,
            questions=[
                QuestionCreate(order=1, text="Оцените неделю (1-5)",
                               question_type=QuestionType.SCALE,
                               type_params={"min": 1, "max": 5}),
                QuestionCreate(order=2, text="Коммуникация в команде?",
                               question_type=QuestionType.MULTIPLE_CHOICE,
                               type_params={"options": ["Отлично", "Хорошо", "Плохо"]}),
                QuestionCreate(order=3, text="Главная проблема недели?",
                               question_type=QuestionType.OPEN_TEXT),
            ],
            schedule=ScheduleConfig(mode=ScheduleMode.MANUAL, time="16:00"),
        )
        template = await svc.create_survey(TestScenario1_TeamSetup.team_id, data)
        assert template.id is not None
        assert len(template.questions) == 3
        TestScenario2_Survey.template_id = template.id
        print(f"\n✅ Опрос создан: «{template.title}» (id={template.id})")

    async def test_07_session_started(self, db):
        from app.services.survey_service import SurveyService
        svc = SurveyService(db)
        session = await svc.start_session(TestScenario2_Survey.template_id)
        assert session.status == SessionStatus.IN_PROGRESS
        TestScenario2_Survey.session_id = session.id
        print(f"✅ Сессия #{session.id} запущена")

    async def test_08_admin_answers(self, db):
        from app.services.survey_service import SurveyService
        from app.api.routers.schemas_survey import SubmitResponse
        from app.models.models import SurveyTemplate, Question

        svc = SurveyService(db)
        from sqlalchemy import select
        result = await db.execute(
            select(Question).where(
                Question.template_id == TestScenario2_Survey.template_id
            ).order_by(Question.order)
        )
        questions = result.scalars().all()

        key_admin = await svc.build_respondent_key(
            TestScenario1_TeamSetup.admin_tg,
            TestScenario2_Survey.session_id,
            is_anonymous=True,
        )

        await svc.submit_response(TestScenario2_Survey.session_id, key_admin,
            SubmitResponse(question_id=questions[0].id, numeric_value=4.0))
        await svc.submit_response(TestScenario2_Survey.session_id, key_admin,
            SubmitResponse(question_id=questions[1].id, choice_value="Хорошо"))
        await svc.submit_response(TestScenario2_Survey.session_id, key_admin,
            SubmitResponse(question_id=questions[2].id,
                           text_value="Нужно улучшить код-ревью"))
        print("✅ Администратор прошёл опрос (оценка: 4, Хорошо)")

    async def test_09_member1_answers(self, db):
        from app.services.survey_service import SurveyService
        from app.api.routers.schemas_survey import SubmitResponse
        from sqlalchemy import select
        from app.models.models import Question

        svc = SurveyService(db)
        result = await db.execute(
            select(Question).where(
                Question.template_id == TestScenario2_Survey.template_id
            ).order_by(Question.order)
        )
        questions = result.scalars().all()

        key = await svc.build_respondent_key(
            TestScenario1_TeamSetup.member1_tg,
            TestScenario2_Survey.session_id,
            is_anonymous=True,
        )

        await svc.submit_response(TestScenario2_Survey.session_id, key,
            SubmitResponse(question_id=questions[0].id, numeric_value=2.0))
        await svc.submit_response(TestScenario2_Survey.session_id, key,
            SubmitResponse(question_id=questions[1].id, choice_value="Плохо"))
        await svc.submit_response(TestScenario2_Survey.session_id, key,
            SubmitResponse(question_id=questions[2].id,
                           text_value="Постоянные задержки с ответами от коллег"))
        print("✅ Участник 1 прошёл опрос (оценка: 2, Плохо — негативный отзыв)")

    async def test_10_member2_answers(self, db):
        from app.services.survey_service import SurveyService
        from app.api.routers.schemas_survey import SubmitResponse
        from sqlalchemy import select
        from app.models.models import Question

        svc = SurveyService(db)
        result = await db.execute(
            select(Question).where(
                Question.template_id == TestScenario2_Survey.template_id
            ).order_by(Question.order)
        )
        questions = result.scalars().all()

        key = await svc.build_respondent_key(
            TestScenario1_TeamSetup.member2_tg,
            TestScenario2_Survey.session_id,
            is_anonymous=True,
        )

        await svc.submit_response(TestScenario2_Survey.session_id, key,
            SubmitResponse(question_id=questions[0].id, numeric_value=3.0))
        await svc.submit_response(TestScenario2_Survey.session_id, key,
            SubmitResponse(question_id=questions[1].id, choice_value="Хорошо"))
        await svc.submit_response(TestScenario2_Survey.session_id, key,
            SubmitResponse(question_id=questions[2].id,
                           text_value="Нагрузка распределена неравномерно"))
        print("✅ Участник 2 прошёл опрос (оценка: 3, Хорошо)")

    async def test_11_all_responses_saved(self, db):
        from sqlalchemy import select, func
        from app.models.models import Response
        result = await db.execute(
            select(func.count(Response.id)).where(
                Response.session_id == TestScenario2_Survey.session_id
            )
        )
        count = result.scalar()
        assert count == 9
        print(f"✅ В БД сохранено {count} ответов")

    async def test_12_respondent_keys_anonymous(self, db):
        from sqlalchemy import select
        from app.models.models import Response
        result = await db.execute(
            select(Response.respondent_key).where(
                Response.session_id == TestScenario2_Survey.session_id
            ).distinct()
        )
        keys = [row[0] for row in result.fetchall()]
        for key in keys:
            assert len(key) == 64, "Анонимный ключ должен быть SHA-256 хэшем"
            assert str(10001) not in key
            assert str(10002) not in key
            assert str(10003) not in key
        print(f"✅ Анонимность сохранена: все ключи — SHA-256 хэши")

    async def test_13_nlp_analysis_runs(self, db):
        from app.nlp.analyzer import FeedbackAnalyzer

        mock_pipeline = MagicMock()
        mock_pipeline.return_value = [[
            {"label": "negative", "score": 0.75},
            {"label": "positive", "score": 0.25},
        ]]

        analyzer = FeedbackAnalyzer(db)
        with patch.object(analyzer.sentiment, '_pipeline', mock_pipeline):
            analyzer.sentiment._pipeline = mock_pipeline
            report = await analyzer.analyze_session(TestScenario2_Survey.session_id)

        assert report is not None
        assert report.session_id == TestScenario2_Survey.session_id
        assert 0.0 <= report.avg_score <= 5.0
        assert abs(report.positive_ratio + report.neutral_ratio + report.negative_ratio - 1.0) < 0.01
        TestScenario2_Survey.analysis_report = report
        print(f"✅ NLP-анализ выполнен: avg={report.avg_score:.2f}, "
              f"pos={report.positive_ratio:.0%}, neg={report.negative_ratio:.0%}")

    async def test_14_analysis_saved_to_db(self, db):
        from sqlalchemy import select
        from app.models.models import AnalysisResult
        result = await db.execute(
            select(AnalysisResult).where(
                AnalysisResult.session_id == TestScenario2_Survey.session_id
            )
        )
        ar = result.scalar_one_or_none()
        assert ar is not None
        assert ar.avg_score is not None
        print(f"✅ Результат анализа в БД: avg_score={ar.avg_score:.2f}")

    async def test_15_second_survey_works(self, db):
        from app.services.survey_service import SurveyService
        from app.api.routers.schemas_survey import SubmitResponse
        from sqlalchemy import select
        from app.models.models import Question

        svc = SurveyService(db)

        session2 = await svc.start_session(TestScenario2_Survey.template_id)
        assert session2.id != TestScenario2_Survey.session_id
        assert session2.status == SessionStatus.IN_PROGRESS

        old_session = await svc._session_repo.get_by_id(TestScenario2_Survey.session_id)
        assert old_session.status == SessionStatus.TIMED_OUT

        result = await db.execute(
            select(Question).where(
                Question.template_id == TestScenario2_Survey.template_id
            ).order_by(Question.order).limit(1)
        )
        q = result.scalar_one()
        key = await svc.build_respondent_key(10002, session2.id, is_anonymous=True)
        resp = await svc.submit_response(session2.id, key,
            SubmitResponse(question_id=q.id, numeric_value=5.0))
        assert resp.id is not None
        print("✅ Повторное прохождение опроса работает корректно")

class TestScenario3_Incidents:

    async def test_16_member_creates_incident(self, db):
        from app.services.incident_service import IncidentService
        from app.api.routers.schemas_other import IncidentCreate

        svc = IncidentService(db)
        data = IncidentCreate(
            title="CI/CD pipeline упал",
            description="Все деплои заблокированы с 14:00",
            category="инфраструктура",
            priority=IncidentPriority.HIGH,
        )
        incident = await svc.create(
            team_id=TestScenario1_TeamSetup.team_id,
            data=data,
            reporter_id=TestScenario1_TeamSetup.member1_id,
        )
        assert incident.id is not None
        assert incident.status == IncidentStatus.NEW
        assert incident.sla_deadline is not None

        TestScenario3_Incidents.incident_id = incident.id
        print(f"\n✅ Инцидент #{incident.id} создан: «{incident.title}» "
              f"(SLA: {incident.sla_deadline.strftime('%H:%M')})")

    async def test_17_admin_assigns_incident(self, db):
        from app.services.incident_service import IncidentService
        svc = IncidentService(db)
        incident = await svc.assign(
            TestScenario3_Incidents.incident_id,
            TestScenario1_TeamSetup.member2_id,
        )
        assert incident.status == IncidentStatus.ASSIGNED
        assert incident.assignee_id == TestScenario1_TeamSetup.member2_id
        print(f"✅ Инцидент назначен участнику 2 (Сергей Сидоров)")

    async def test_18_incident_taken_to_work(self, db):
        from app.services.incident_service import IncidentService
        svc = IncidentService(db)
        incident = await svc.transition(
            TestScenario3_Incidents.incident_id,
            IncidentStatus.IN_PROGRESS,
            comment="Начал расследование",
        )
        assert incident.status == IncidentStatus.IN_PROGRESS
        print("✅ Инцидент взят в работу")

    async def test_19_incident_resolved(self, db):
        from app.services.incident_service import IncidentService
        svc = IncidentService(db)
        incident = await svc.transition(
            TestScenario3_Incidents.incident_id,
            IncidentStatus.RESOLVED,
            comment="Исправлена конфигурация Jenkins",
        )
        assert incident.status == IncidentStatus.RESOLVED
        assert incident.resolved_at is not None
        print("✅ Инцидент решён")

    async def test_20_incident_closed(self, db):
        from app.services.incident_service import IncidentService
        svc = IncidentService(db)
        incident = await svc.transition(
            TestScenario3_Incidents.incident_id,
            IncidentStatus.CLOSED,
        )
        assert incident.status == IncidentStatus.CLOSED
        assert incident.closed_at is not None
        print("✅ Инцидент закрыт")

    async def test_21_history_complete(self, db):
        from app.services.incident_service import IncidentService
        svc = IncidentService(db)
        inc = await svc._repo.get_with_history(TestScenario3_Incidents.incident_id)

        assert len(inc.history) >= 5
        statuses = [h.new_status for h in inc.history]
        assert "resolved" in statuses
        assert "closed" in statuses
        print(f"✅ История инцидента: {len(inc.history)} записей")

    async def test_22_invalid_transition_blocked(self, db):
        from app.services.incident_service import IncidentService
        svc = IncidentService(db)
        with pytest.raises(ValueError, match="недопустим"):
            await svc.transition(
                TestScenario3_Incidents.incident_id,
                IncidentStatus.IN_PROGRESS,
            )
        print("✅ Недопустимый переход статуса заблокирован")

class TestScenario4_Rotation:

    async def test_23_admin_creates_duty(self, db):
        from app.services.rotation_service import RotationService
        from app.api.routers.schemas_other import DutyCreate

        svc = RotationService(db)
        data = DutyCreate(
            name="Дежурный по поддержке",
            algorithm=RotationAlgorithm.CYCLIC,
            schedule_mode=ScheduleMode.WEEKLY,
            schedule_day_of_week=0,
        )
        duty = await svc.create_duty(TestScenario1_TeamSetup.team_id, data)
        assert duty.id is not None
        TestScenario4_Rotation.duty_id = duty.id
        print(f"\n✅ Дежурство настроено: «{duty.name}» (циклическая ротация)")

    async def test_24_first_rotation(self, db):
        from app.services.rotation_service import RotationService
        svc = RotationService(db)
        rotation = await svc.execute_rotation(TestScenario4_Rotation.duty_id)
        assert rotation.id is not None
        assert rotation.is_current is True
        TestScenario4_Rotation.first_assignee = rotation.assignee_id
        print(f"✅ Ротация #1: назначен участник id={rotation.assignee_id}")

    async def test_25_second_rotation_different(self, db):
        from app.services.rotation_service import RotationService
        svc = RotationService(db)
        rotation = await svc.execute_rotation(TestScenario4_Rotation.duty_id)
        assert rotation.assignee_id != TestScenario4_Rotation.first_assignee
        print(f"✅ Ротация #2: назначен другой участник id={rotation.assignee_id}")

    async def test_26_previous_deactivated(self, db):
        from app.repositories import RotationRepository
        from sqlalchemy import select
        from app.models.models import Rotation
        result = await db.execute(
            select(Rotation).where(
                Rotation.duty_id == TestScenario4_Rotation.duty_id
            ).order_by(Rotation.assigned_at)
        )
        rotations = result.scalars().all()
        assert len(rotations) == 2
        assert rotations[0].is_current is False
        assert rotations[1].is_current is True
        print("✅ Предыдущее назначение деактивировано")

    async def test_27_get_current_assignee(self, db):
        from app.services.rotation_service import RotationService
        svc = RotationService(db)
        assignee = await svc.get_current_assignee(TestScenario4_Rotation.duty_id)
        assert assignee is not None
        print(f"✅ Текущий дежурный: {assignee.full_name}")

class TestScenario5_TeamManagement:

    async def test_28_admin_renames_team(self, db):
        from app.services.team_service import TeamService
        svc = TeamService(db)
        team = await svc.rename_team(TestScenario1_TeamSetup.team_id, "Core Backend Team")
        assert team.name == "Core Backend Team"
        print(f"\n✅ Команда переименована: «{team.name}»")

    async def test_29_admin_regenerates_invite(self, db):
        from app.services.team_service import TeamService
        svc = TeamService(db)
        old_code = TestScenario1_TeamSetup.invite
        new_code = await svc.regenerate_invite_code(TestScenario1_TeamSetup.team_id)
        assert new_code != old_code

        result = await svc.join_by_code(old_code, 99001, "Чужой")
        assert result is None
        print(f"✅ Инвайт-код обновлён. Старый код {old_code} больше не работает")

    async def test_30_remove_member(self, db):
        from app.services.team_service import TeamService
        svc = TeamService(db)
        ok = await svc.remove_member(
            TestScenario1_TeamSetup.team_id,
            TestScenario1_TeamSetup.member2_id,
        )
        assert ok is True
        members = await svc.get_members(TestScenario1_TeamSetup.team_id)
        ids = [m.id for m in members]
        assert TestScenario1_TeamSetup.member2_id not in ids
        print("✅ Участник 2 (Сергей Сидоров) удалён из команды")

    async def test_31_new_member_joins(self, db):
        from app.services.team_service import TeamService
        svc = TeamService(db)

        from sqlalchemy import select
        from app.models.models import Team
        result = await db.execute(
            select(Team).where(Team.id == TestScenario1_TeamSetup.team_id)
        )
        team = result.scalar_one()
        new_code = team.invite_code

        join_result = await svc.join_by_code(new_code, 10004, "Новый Разработчик")
        assert join_result is not None
        user, _ = join_result
        assert user.team_id == TestScenario1_TeamSetup.team_id
        print(f"✅ Новый участник присоединился по коду {new_code}")

    async def test_32_final_team_state(self, db):
        from app.services.team_service import TeamService
        svc = TeamService(db)
        members = await svc.get_members(TestScenario1_TeamSetup.team_id)
        names = [m.full_name for m in members]
        print(f"\n✅ Финальный состав команды ({len(members)} чел.): {', '.join(names)}")
        assert len(members) == 3
