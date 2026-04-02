from __future__ import annotations

from sqlalchemy import select, and_

from app.models import Duty, Rotation, User
from app.repositories.base import BaseRepository

class DutyRepository(BaseRepository[Duty]):
    model = Duty

    async def get_active_by_team(self, team_id: int) -> list[Duty]:
        result = await self._session.execute(
            select(Duty).where(
                and_(Duty.team_id == team_id, Duty.is_active.is_(True))
            )
        )
        return list(result.scalars().all())

class RotationRepository(BaseRepository[Rotation]):
    model = Rotation

    async def get_current_for_duty(self, duty_id: int) -> Rotation | None:
        result = await self._session.execute(
            select(Rotation).where(
                and_(
                    Rotation.duty_id == duty_id,
                    Rotation.is_current.is_(True),
                )
            )
        )
        return result.scalar_one_or_none()

    async def get_history_for_duty(
        self, duty_id: int, limit: int = 20
    ) -> list[Rotation]:
        result = await self._session.execute(
            select(Rotation)
            .where(Rotation.duty_id == duty_id)
            .order_by(Rotation.assigned_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def deactivate_current(self, duty_id: int) -> None:
        current = await self.get_current_for_duty(duty_id)
        if current:
            current.is_current = False
            await self._session.flush()
