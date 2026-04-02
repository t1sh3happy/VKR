from __future__ import annotations

from sqlalchemy import select, and_
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    SurveyTemplate, SurveyStatus,
    SurveySession, SessionStatus,
    Response, Question,
)
from app.repositories.base import BaseRepository

class SurveyTemplateRepository(BaseRepository[SurveyTemplate]):
    model = SurveyTemplate

    async def get_by_id_with_questions(self, template_id: int) -> SurveyTemplate | None:
        result = await self._session.execute(
            select(SurveyTemplate)
            .where(SurveyTemplate.id == template_id)
            .options(selectinload(SurveyTemplate.questions))
        )
        return result.scalar_one_or_none()

    async def get_active_by_team(self, team_id: int) -> list[SurveyTemplate]:
        result = await self._session.execute(
            select(SurveyTemplate)
            .where(
                and_(
                    SurveyTemplate.team_id == team_id,
                    SurveyTemplate.status == SurveyStatus.ACTIVE,
                )
            )
            .options(selectinload(SurveyTemplate.questions))
            .order_by(SurveyTemplate.created_at.desc())
        )
        return list(result.scalars().all())

    async def get_all_by_team(self, team_id: int) -> list[SurveyTemplate]:
        result = await self._session.execute(
            select(SurveyTemplate)
            .where(SurveyTemplate.team_id == team_id)
            .options(selectinload(SurveyTemplate.questions))
            .order_by(SurveyTemplate.created_at.desc())
        )
        return list(result.scalars().all())

class SurveySessionRepository(BaseRepository[SurveySession]):
    model = SurveySession

    async def get_active_for_template(self, template_id: int) -> SurveySession | None:
        result = await self._session.execute(
            select(SurveySession)
            .where(
                and_(
                    SurveySession.template_id == template_id,
                    SurveySession.status == SessionStatus.IN_PROGRESS,
                )
            )
        )
        return result.scalar_one_or_none()

    async def get_completed_by_team(
        self, team_id: int, limit: int = 30
    ) -> list[SurveySession]:
        result = await self._session.execute(
            select(SurveySession)
            .join(SurveyTemplate)
            .where(
                and_(
                    SurveyTemplate.team_id == team_id,
                    SurveySession.status == SessionStatus.COMPLETED,
                )
            )
            .order_by(SurveySession.completed_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

class ResponseRepository(BaseRepository[Response]):
    model = Response

    async def get_by_session(self, session_id: int) -> list[Response]:
        result = await self._session.execute(
            select(Response)
            .where(Response.session_id == session_id)
            .options(selectinload(Response.question))
        )
        return list(result.scalars().all())

    async def get_text_responses_by_session(self, session_id: int) -> list[Response]:
        result = await self._session.execute(
            select(Response)
            .join(Question)
            .where(
                and_(
                    Response.session_id == session_id,
                    Response.text_value.isnot(None),
                    Response.text_value != "",
                )
            )
        )
        return list(result.scalars().all())

    async def respondent_answered(
        self, session_id: int, question_id: int, respondent_key: str
    ) -> bool:
        result = await self._session.execute(
            select(Response).where(
                and_(
                    Response.session_id == session_id,
                    Response.question_id == question_id,
                    Response.respondent_key == respondent_key,
                )
            )
        )
        return result.scalar_one_or_none() is not None
