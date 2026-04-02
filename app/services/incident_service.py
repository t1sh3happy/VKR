from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Incident, IncidentHistory, IncidentPriority, IncidentStatus
from app.repositories import IncidentRepository, IncidentHistoryRepository
from app.api.routers.schemas_other import IncidentCreate

SLA_HOURS: dict[IncidentPriority, int] = {
    IncidentPriority.LOW:      72,
    IncidentPriority.MEDIUM:   24,
    IncidentPriority.HIGH:      8,
    IncidentPriority.CRITICAL:  2,
}

ALLOWED_TRANSITIONS: dict[IncidentStatus, list[IncidentStatus]] = {
    IncidentStatus.NEW:         [IncidentStatus.ASSIGNED, IncidentStatus.IN_PROGRESS],
    IncidentStatus.ASSIGNED:    [IncidentStatus.IN_PROGRESS],
    IncidentStatus.IN_PROGRESS: [IncidentStatus.RESOLVED],
    IncidentStatus.RESOLVED:    [IncidentStatus.CLOSED, IncidentStatus.IN_PROGRESS],
    IncidentStatus.CLOSED:      [],
}

class IncidentService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repo         = IncidentRepository(session)
        self._history_repo = IncidentHistoryRepository(session)

    async def create(
        self,
        team_id: int,
        data: IncidentCreate,
        reporter_id: int | None = None,
        assignee_id: int | None = None,
    ) -> Incident:
        now      = datetime.utcnow()
        deadline = now + timedelta(hours=SLA_HOURS[data.priority])

        incident = Incident(
            team_id=team_id,
            title=data.title,
            description=data.description,
            category=data.category,
            priority=data.priority,
            reporter_id=reporter_id,
            assignee_id=assignee_id,
            sla_deadline=deadline,
        )
        incident = await self._repo.create(incident)
        await self._add_history(incident.id, None, None, IncidentStatus.NEW, "Инцидент создан")
        return incident

    async def transition(
        self,
        incident_id: int,
        new_status: IncidentStatus,
        changed_by_id: int | None = None,
        comment: str | None = None,
    ) -> Incident:
        incident = await self._repo.get_by_id(incident_id)
        if not incident:
            raise ValueError(f"Инцидент {incident_id} не найден")

        allowed = ALLOWED_TRANSITIONS.get(incident.status, [])
        if new_status not in allowed:
            raise ValueError(f"Переход {incident.status} → {new_status} недопустим")

        old_status       = incident.status
        incident.status  = new_status
        now              = datetime.utcnow()

        if new_status == IncidentStatus.RESOLVED:
            incident.resolved_at = now
        elif new_status == IncidentStatus.CLOSED:
            incident.closed_at = now

        await self._session.flush()
        await self._add_history(incident_id, changed_by_id, old_status, new_status, comment)
        return incident

    async def assign(self, incident_id: int, assignee_id: int) -> Incident:
        incident = await self._repo.get_by_id(incident_id)
        if not incident:
            raise ValueError(f"Инцидент {incident_id} не найден")
        incident.assignee_id = assignee_id
        if incident.status == IncidentStatus.NEW:
            incident.status = IncidentStatus.ASSIGNED
        await self._session.flush()
        return incident

    async def get_by_team(
        self, team_id: int, status: IncidentStatus | None = None
    ) -> list[Incident]:
        return await self._repo.get_by_team(team_id, status)

    async def check_overdue(self) -> list[Incident]:
        now = datetime.utcnow()
        return await self._repo.get_open_overdue(now)

    async def _add_history(
        self,
        incident_id: int,
        changed_by_id: int | None,
        old_status: IncidentStatus | None,
        new_status: IncidentStatus,
        comment: str | None,
    ) -> None:
        entry = IncidentHistory(
            incident_id=incident_id,
            changed_by_id=changed_by_id,
            old_status=old_status.value if old_status else None,
            new_status=new_status.value,
            comment=comment,
        )
        self._session.add(entry)
        await self._session.flush()
