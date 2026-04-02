import pytest
import pytest_asyncio
from app.models.models import IncidentPriority, IncidentStatus
from app.services.incident_service import IncidentService, SLA_HOURS
from app.api.routers.schemas_other import IncidentCreate

@pytest_asyncio.fixture
async def svc(db):
    return IncidentService(db)

@pytest_asyncio.fixture
async def incident(svc, team):
    data = IncidentCreate(title="Тестовый инцидент",
                          category="процессы", priority=IncidentPriority.MEDIUM)
    return await svc.create(team_id=team.id, data=data)

class TestCreate:
    async def test_creates_with_new_status(self, svc, team):
        data = IncidentCreate(title="X", category="test", priority=IncidentPriority.LOW)
        inc = await svc.create(team.id, data)
        assert inc.id is not None
        assert inc.status == IncidentStatus.NEW

    async def test_sla_set_by_priority(self, svc, team):
        for priority, hours in SLA_HOURS.items():
            data = IncidentCreate(title=f"p={priority}", category="x", priority=priority)
            inc = await svc.create(team.id, data)
            delta = inc.sla_deadline - inc.created_at
            assert abs(delta.total_seconds() / 3600 - hours) < 0.1

    async def test_reporter_saved(self, svc, team, member):
        data = IncidentCreate(title="Rep", category="x", priority=IncidentPriority.LOW)
        inc = await svc.create(team.id, data, reporter_id=member.id)
        assert inc.reporter_id == member.id

class TestTransitions:
    async def test_new_to_in_progress(self, svc, incident):
        updated = await svc.transition(incident.id, IncidentStatus.IN_PROGRESS)
        assert updated.status == IncidentStatus.IN_PROGRESS

    async def test_full_lifecycle(self, svc, team):
        data = IncidentCreate(title="Full", category="x", priority=IncidentPriority.LOW)
        inc = await svc.create(team.id, data)
        inc = await svc.transition(inc.id, IncidentStatus.IN_PROGRESS)
        inc = await svc.transition(inc.id, IncidentStatus.RESOLVED)
        inc = await svc.transition(inc.id, IncidentStatus.CLOSED)
        assert inc.status == IncidentStatus.CLOSED

    async def test_invalid_transition_raises(self, svc, incident):
        with pytest.raises(ValueError, match="недопустим"):
            await svc.transition(incident.id, IncidentStatus.CLOSED)

    async def test_closed_is_terminal(self, svc, team):
        data = IncidentCreate(title="Close", category="x", priority=IncidentPriority.LOW)
        inc = await svc.create(team.id, data)
        await svc.transition(inc.id, IncidentStatus.IN_PROGRESS)
        await svc.transition(inc.id, IncidentStatus.RESOLVED)
        await svc.transition(inc.id, IncidentStatus.CLOSED)
        with pytest.raises(ValueError):
            await svc.transition(inc.id, IncidentStatus.IN_PROGRESS)

    async def test_history_recorded(self, svc, incident):
        await svc.transition(incident.id, IncidentStatus.IN_PROGRESS, comment="Взяли в работу")
        inc_with_hist = await svc._repo.get_with_history(incident.id)
        assert len(inc_with_hist.history) >= 2

    async def test_resolved_sets_timestamp(self, svc, incident):
        await svc.transition(incident.id, IncidentStatus.IN_PROGRESS)
        resolved = await svc.transition(incident.id, IncidentStatus.RESOLVED)
        assert resolved.resolved_at is not None

class TestAssign:
    async def test_assign_changes_assignee(self, svc, incident, member):
        updated = await svc.assign(incident.id, member.id)
        assert updated.assignee_id == member.id

    async def test_assign_new_sets_assigned_status(self, svc, team, member):
        data = IncidentCreate(title="Assign", category="x", priority=IncidentPriority.LOW)
        inc = await svc.create(team.id, data)
        updated = await svc.assign(inc.id, member.id)
        assert updated.status == IncidentStatus.ASSIGNED
