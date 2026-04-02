from __future__ import annotations

import random
import string
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update

from app.models.models import Team, User, UserRole

def _generate_code(length: int = 8) -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(random.choices(alphabet, k=length))

class TeamService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_team(self, name: str, admin_telegram_id: int,
                          admin_name: str) -> tuple[Team, User]:
        code = _generate_code()

        while await self._get_team_by_code(code):
            code = _generate_code()

        team = Team(name=name, invite_code=code)
        self._session.add(team)
        await self._session.flush()

        admin = User(
            team_id=team.id,
            telegram_id=admin_telegram_id,
            full_name=admin_name,
            role=UserRole.ADMIN,
            is_active=True,
        )
        self._session.add(admin)
        await self._session.flush()
        return team, admin

    async def join_by_code(self, code: str, telegram_id: int,
                           full_name: str, username: str | None = None
                           ) -> tuple[User, Team] | None:
        team = await self._get_team_by_code(code.upper().strip())
        if not team:
            return None

        existing = await self._get_user_by_telegram(telegram_id)
        if existing:
            if existing.team_id == team.id:
                if not existing.is_active:

                    existing.is_active = True
                    await self._session.flush()
                return existing, team

            existing.team_id = team.id
            existing.is_active = True
            await self._session.flush()
            return existing, team

        user = User(
            team_id=team.id,
            telegram_id=telegram_id,
            full_name=full_name,
            username=username,
            role=UserRole.MEMBER,
            is_active=True,
        )
        self._session.add(user)
        await self._session.flush()
        return user, team

    async def get_members(self, team_id: int) -> list[User]:
        result = await self._session.execute(
            select(User)
            .where(User.team_id == team_id, User.is_active.is_(True))
            .order_by(User.role.desc(), User.full_name)
        )
        return list(result.scalars().all())

    async def remove_member(self, team_id: int, user_id: int) -> bool:
        result = await self._session.execute(
            select(User).where(
                User.id == user_id,
                User.team_id == team_id,
                User.role != UserRole.ADMIN,
            )
        )
        user = result.scalar_one_or_none()
        if not user:
            return False
        user.is_active = False
        await self._session.flush()
        return True

    async def promote_to_admin(self, team_id: int, user_id: int) -> bool:
        result = await self._session.execute(
            select(User).where(User.id == user_id, User.team_id == team_id)
        )
        user = result.scalar_one_or_none()
        if not user:
            return False
        user.role = UserRole.ADMIN
        await self._session.flush()
        return True

    async def regenerate_invite_code(self, team_id: int) -> str:
        team = await self._session.get(Team, team_id)
        if not team:
            raise ValueError("Команда не найдена")
        code = _generate_code()
        while await self._get_team_by_code(code):
            code = _generate_code()
        team.invite_code = code
        await self._session.flush()
        return code

    async def rename_team(self, team_id: int, new_name: str) -> Team:
        team = await self._session.get(Team, team_id)
        if not team:
            raise ValueError("Команда не найдена")
        team.name = new_name
        await self._session.flush()
        return team

    async def _get_team_by_code(self, code: str) -> Team | None:
        result = await self._session.execute(
            select(Team).where(Team.invite_code == code)
        )
        return result.scalar_one_or_none()

    async def _get_user_by_telegram(self, telegram_id: int) -> User | None:
        result = await self._session.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        return result.scalar_one_or_none()
