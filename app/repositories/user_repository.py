from __future__ import annotations

from sqlalchemy import select

from app.models import User, Team, UserRole
from app.repositories.base import BaseRepository

class UserRepository(BaseRepository[User]):
    model = User

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        result = await self._session.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        return result.scalar_one_or_none()

    async def get_active_by_team(self, team_id: int) -> list[User]:
        result = await self._session.execute(
            select(User).where(
                User.team_id == team_id,
                User.is_active.is_(True),
            )
        )
        return list(result.scalars().all())

    async def get_admins_by_team(self, team_id: int) -> list[User]:
        result = await self._session.execute(
            select(User).where(
                User.team_id == team_id,
                User.role == UserRole.ADMIN,
                User.is_active.is_(True),
            )
        )
        return list(result.scalars().all())

class TeamRepository(BaseRepository[Team]):
    model = Team
