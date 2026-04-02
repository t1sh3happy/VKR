import pytest
import pytest_asyncio
from app.models.models import RotationAlgorithm, ScheduleMode, User
from app.services.rotation_service import RotationService
from app.api.routers.schemas_other import DutyCreate

@pytest_asyncio.fixture
async def svc(db):
    return RotationService(db)

@pytest_asyncio.fixture
async def users(db, team):
    result = []
    for i in range(4):
        u = User(team_id=team.id, telegram_id=300000 + i,
                 full_name=f"User{i}", is_active=True)
        db.add(u)
        result.append(u)
    await db.flush()
    return result

@pytest_asyncio.fixture
async def cyclic_duty(svc, team):
    data = DutyCreate(name="Дежурство", algorithm=RotationAlgorithm.CYCLIC,
                      schedule_mode=ScheduleMode.WEEKLY)
    return await svc.create_duty(team.id, data)

class TestCyclic:
    async def test_first_rotation_assigns_index_0(self, svc, cyclic_duty, users):
        rot = await svc.execute_rotation(cyclic_duty.id)
        assert rot.assignee_id == users[0].id

    async def test_sequential_order(self, svc, cyclic_duty, users):
        assigned = []
        for _ in range(len(users)):
            rot = await svc.execute_rotation(cyclic_duty.id)
            assigned.append(rot.assignee_id)
        assert assigned == [u.id for u in users]

    async def test_wraps_around(self, svc, cyclic_duty, users):
        for _ in range(len(users)):
            await svc.execute_rotation(cyclic_duty.id)
        rot = await svc.execute_rotation(cyclic_duty.id)
        assert rot.assignee_id == users[0].id

    async def test_previous_deactivated(self, svc, cyclic_duty, users):
        from app.repositories import RotationRepository
        rot1 = await svc.execute_rotation(cyclic_duty.id)
        rot2 = await svc.execute_rotation(cyclic_duty.id)
        repo = RotationRepository(svc._session)
        old = await repo.get_by_id(rot1.id)
        assert not old.is_current
        assert rot2.is_current

class TestRandom:
    async def test_assigns_valid_user(self, svc, team, users):
        data = DutyCreate(name="Random", algorithm=RotationAlgorithm.RANDOM,
                          schedule_mode=ScheduleMode.WEEKLY)
        duty = await svc.create_duty(team.id, data)
        valid_ids = {u.id for u in users}
        for _ in range(8):
            rot = await svc.execute_rotation(duty.id)
            assert rot.assignee_id in valid_ids

class TestGetCurrent:
    async def test_no_current_before_rotation(self, svc, cyclic_duty, users):
        assignee = await svc.get_current_assignee(cyclic_duty.id)
        assert assignee is None

    async def test_current_after_rotation(self, svc, cyclic_duty, users):
        await svc.execute_rotation(cyclic_duty.id)
        assignee = await svc.get_current_assignee(cyclic_duty.id)
        assert assignee is not None
        assert assignee.id == users[0].id
