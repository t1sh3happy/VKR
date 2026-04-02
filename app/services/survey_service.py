from __future__ import annotations

import json
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import anonymise_user_id
from app.models import (
    Question, Response,
    SurveySession, SurveyStatus,
    SurveyTemplate, SessionStatus,
)
from app.repositories import (
    ResponseRepository,
    SurveySessionRepository,
    SurveyTemplateRepository,
)
from app.api.routers.schemas_survey import SurveyTemplateCreate, SubmitResponse

SESSION_TIMEOUT_HOURS = 24

class SurveyService:
    def __init__(self, session: AsyncSession) -> None:
        self._session       = session
        self._template_repo = SurveyTemplateRepository(session)
        self._session_repo  = SurveySessionRepository(session)
        self._response_repo = ResponseRepository(session)

    async def create_survey(
        self, team_id: int, data: SurveyTemplateCreate
    ) -> SurveyTemplate:
        template = SurveyTemplate(
            team_id=team_id,
            title=data.title,
            description=data.description,
            is_anonymous=data.is_anonymous,
            schedule_mode=data.schedule.mode,
            schedule_time=data.schedule.time,
            schedule_day_of_week=data.schedule.day_of_week,
            schedule_interval_days=data.schedule.interval_days,
        )
        await self._template_repo.create(template)

        for q in data.questions:
            question = Question(
                template_id=template.id,
                order=q.order,
                text=q.text,
                question_type=q.question_type,
                type_params=json.dumps(q.type_params) if q.type_params else None,
                is_required=q.is_required,
            )
            self._session.add(question)

        await self._session.flush()
        return await self._template_repo.get_by_id_with_questions(template.id)

    async def get_survey(self, survey_id: int) -> SurveyTemplate | None:
        return await self._template_repo.get_by_id_with_questions(survey_id)

    async def archive_survey(self, survey_id: int) -> SurveyTemplate | None:
        template = await self._template_repo.get_by_id(survey_id)
        if template:
            template.status = SurveyStatus.ARCHIVED
            await self._session.flush()
        return template

    async def get_or_create_session(self, template_id: int) -> tuple[SurveySession, bool]:
        from sqlalchemy import select, desc

        active = await self._session_repo.get_active_for_template(template_id)
        if active:
            return active, False

        result = await self._session.execute(
            select(SurveySession)
            .where(SurveySession.template_id == template_id)
            .order_by(desc(SurveySession.started_at))
            .limit(1)
        )
        last = result.scalar_one_or_none()
        if last:

            return last, False

        now  = datetime.utcnow()
        sess = SurveySession(
            template_id=template_id,
            status=SessionStatus.IN_PROGRESS,
            timeout_at=now + timedelta(hours=SESSION_TIMEOUT_HOURS),
        )
        created = await self._session_repo.create(sess)
        return created, True

    async def admin_start_new_session(self, template_id: int) -> SurveySession:
        existing = await self._session_repo.get_active_for_template(template_id)
        if existing:

            responses = await self._response_repo.get_by_session(existing.id)
            if responses:
                existing.status       = SessionStatus.COMPLETED
            else:
                existing.status       = SessionStatus.TIMED_OUT
            existing.completed_at = datetime.utcnow()
            await self._session.flush()

            if responses:
                from app.core.events import event_bus, Events
                await event_bus.publish(
                    Events.SURVEY_COMPLETED, session_id=existing.id
                )

        now  = datetime.utcnow()
        sess = SurveySession(
            template_id=template_id,
            status=SessionStatus.IN_PROGRESS,
            timeout_at=now + timedelta(hours=SESSION_TIMEOUT_HOURS),
        )
        return await self._session_repo.create(sess)

    async def complete_session(self, session_id: int) -> None:
        sess = await self._session_repo.get_by_id(session_id)
        if sess and sess.status == SessionStatus.IN_PROGRESS:
            sess.status       = SessionStatus.COMPLETED
            sess.completed_at = datetime.utcnow()
            await self._session.flush()

    async def submit_response(
        self,
        session_id: int,
        respondent_key: str,
        data: SubmitResponse,
        user_id: int | None = None,
    ) -> Response:
        already = await self._response_repo.respondent_answered(
            session_id, data.question_id, respondent_key
        )
        if already:
            raise ValueError("Вы уже ответили на этот вопрос")

        resp = Response(
            session_id=session_id,
            question_id=data.question_id,
            respondent_key=respondent_key,
            user_id=user_id,
            numeric_value=data.numeric_value,
            text_value=data.text_value,
            choice_value=data.choice_value,
        )
        return await self._response_repo.create(resp)

    async def already_answered_session(
        self, session_id: int, respondent_key: str, question_count: int
    ) -> bool:
        from sqlalchemy import select, func
        from app.models import Response as R
        result = await self._session.execute(
            select(func.count(R.id)).where(
                R.session_id == session_id,
                R.respondent_key == respondent_key,
            )
        )
        answered = result.scalar() or 0
        return answered >= question_count

    async def build_respondent_key(
        self,
        telegram_id: int,
        session_id: int,
        is_anonymous: bool,
    ) -> str:
        if is_anonymous:
            return anonymise_user_id(telegram_id, session_id)
        return str(telegram_id)

    async def timeout_session(self, session_id: int) -> None:
        sess = await self._session_repo.get_by_id(session_id)
        if sess and sess.status == SessionStatus.IN_PROGRESS:
            sess.status       = SessionStatus.TIMED_OUT
            sess.completed_at = datetime.utcnow()
            await self._session.flush()
