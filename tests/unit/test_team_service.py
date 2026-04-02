import pytest
import pytest_asyncio
from app.services.team_service import TeamService
from app.models.models import UserRole

@pytest_asyncio.fixture
async def svc(db):
    return TeamService(db)

class TestCreateTeam:
    async def test_creates_team_and_admin(self, svc):
        team, admin = await svc.create_team("Команда А", 555001, "Иван")
        assert team.id is not None
        assert team.name == "Команда А"
        assert team.invite_code is not None
        assert len(team.invite_code) == 8
        assert admin.role == UserRole.ADMIN
        assert admin.team_id == team.id

    async def test_invite_code_unique(self, svc):
        t1, _ = await svc.create_team("T1", 555002, "A")
        t2, _ = await svc.create_team("T2", 555003, "B")
        assert t1.invite_code != t2.invite_code

    async def test_invite_code_uppercase(self, svc):
        team, _ = await svc.create_team("T3", 555004, "C")
        assert team.invite_code == team.invite_code.upper()

class TestJoinByCode:
    async def test_join_valid_code(self, svc):
        team, _ = await svc.create_team("Join Test", 555010, "Admin")
        result = await svc.join_by_code(team.invite_code, 555011, "Участник")
        assert result is not None
        user, joined_team = result
        assert joined_team.id == team.id
        assert user.role == UserRole.MEMBER

    async def test_join_invalid_code_returns_none(self, svc):
        result = await svc.join_by_code("INVALID1", 555012, "X")
        assert result is None

    async def test_join_case_insensitive(self, svc):
        team, _ = await svc.create_team("Case Test", 555013, "Admin")
        code_lower = team.invite_code.lower()
        result = await svc.join_by_code(code_lower, 555014, "User")
        assert result is not None

    async def test_rejoin_same_team(self, svc):
        team, _ = await svc.create_team("Rejoin", 555015, "Admin")
        await svc.join_by_code(team.invite_code, 555016, "User")
        result2 = await svc.join_by_code(team.invite_code, 555016, "User")
        assert result2 is not None
        user, _ = result2
        assert user.telegram_id == 555016

class TestManageMembers:
    async def test_get_members(self, svc):
        team, admin = await svc.create_team("Members", 555020, "Admin")
        await svc.join_by_code(team.invite_code, 555021, "User1")
        await svc.join_by_code(team.invite_code, 555022, "User2")
        members = await svc.get_members(team.id)
        assert len(members) == 3

    async def test_remove_member(self, svc):
        team, admin = await svc.create_team("Remove", 555030, "Admin")
        result = await svc.join_by_code(team.invite_code, 555031, "ToRemove")
        user, _ = result
        ok = await svc.remove_member(team.id, user.id)
        assert ok is True
        members = await svc.get_members(team.id)
        ids = [m.id for m in members]
        assert user.id not in ids

    async def test_cannot_remove_admin(self, svc):
        team, admin = await svc.create_team("Admin Remove", 555040, "Admin")
        ok = await svc.remove_member(team.id, admin.id)
        assert ok is False

    async def test_promote_to_admin(self, svc):
        team, _ = await svc.create_team("Promote", 555050, "Admin")
        result = await svc.join_by_code(team.invite_code, 555051, "Future Admin")
        user, _ = result
        ok = await svc.promote_to_admin(team.id, user.id)
        assert ok is True
        members = await svc.get_members(team.id)
        promoted = next(m for m in members if m.id == user.id)
        assert promoted.role == UserRole.ADMIN

    async def test_regenerate_invite_code(self, svc):
        team, _ = await svc.create_team("Regen", 555060, "Admin")
        old_code = team.invite_code
        new_code = await svc.regenerate_invite_code(team.id)
        assert new_code != old_code

        result = await svc.join_by_code(old_code, 555061, "User")
        assert result is None

    async def test_rename_team(self, svc):
        team, _ = await svc.create_team("Old Name", 555070, "Admin")
        updated = await svc.rename_team(team.id, "New Name")
        assert updated.name == "New Name"
