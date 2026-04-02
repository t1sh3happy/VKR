from __future__ import annotations

from sqlalchemy import select, and_
from sqlalchemy.orm import selectinload

from app.models import Incident, IncidentStatus, IncidentHistory
from app.repositories.base import BaseRepository

class IncidentRepository(BaseRepository[Incident]):
    model = Incident

    async def get_by_team(
        self,
        team_id: int,
        status: IncidentStatus | None = None,
    ) -> list[Incident]:
        query = select(Incident).where(Incident.team_id == team_id)
        if status:
            query = query.where(Incident.status == status)
        query = query.order_by(Incident.created_at.desc())
        result = await self._session.execute(query)
        return list(result.scalars().all())

    async def get_open_overdue(self, now) -> list[Incident]:
        result = await self._session.execute(
            select(Incident).where(
                and_(
                    Incident.sla_deadline <= now,
                    Incident.status.notin_(
                        [IncidentStatus.RESOLVED, IncidentStatus.CLOSED]
                    ),
                )
            )
        )
        return list(result.scalars().all())

    async def get_with_history(self, incident_id: int) -> Incident | None:
        result = await self._session.execute(
            select(Incident)
            .where(Incident.id == incident_id)
            .options(selectinload(Incident.history))
        )
        return result.scalar_one_or_none()

class IncidentHistoryRepository(BaseRepository[IncidentHistory]):
    model = IncidentHistory
