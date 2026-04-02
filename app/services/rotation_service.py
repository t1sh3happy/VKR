from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Duty, Rotation, RotationAlgorithm, User
from app.repositories import DutyRepository, RotationRepository, UserRepository
from app.api.routers.schemas_other import DutyCreate

class RotationService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._duty_repo = DutyRepository(session)
        self._rotation_repo = RotationRepository(session)
        self._user_repo = UserRepository(session)

    async def create_duty(self, team_id: int, data: DutyCreate) -> Duty:
        duty = Duty(
            team_id=team_id,
            name=data.name,
            description=data.description,
            algorithm=data.algorithm,
            schedule_mode=data.schedule_mode,
            schedule_day_of_week=data.schedule_day_of_week,
        )
        return await self._duty_repo.create(duty)

    async def execute_rotation(self, duty_id: int) -> Rotation:
        duty = await self._duty_repo.get_by_id(duty_id)
        if not duty:
            raise ValueError(f"Дежурство {duty_id} не найдено")

        members = await self._user_repo.get_active_by_team(duty.team_id)
        if not members:
            raise ValueError("В команде нет активных участников")

        await self._rotation_repo.deactivate_current(duty_id)

        assignee = self._pick_assignee(duty, members)

        now = datetime.now(timezone.utc)
        rotation = Rotation(
            duty_id=duty_id,
            assignee_id=assignee.id,
            assigned_at=now,
            valid_until=now + timedelta(days=7),
            is_current=True,
        )
        rotation = await self._rotation_repo.create(rotation)

        if duty.algorithm == RotationAlgorithm.CYCLIC:
            duty.current_index = (duty.current_index + 1) % len(members)
            await self._session.flush()

        return rotation

    def _pick_assignee(self, duty: Duty, members: list[User]) -> User:
        if duty.algorithm == RotationAlgorithm.CYCLIC:
            idx = duty.current_index % len(members)
            return members[idx]

        if duty.algorithm == RotationAlgorithm.RANDOM:
            return random.choice(members)

        idx = duty.current_index % len(members)
        return members[idx]

    async def get_current_assignee(self, duty_id: int) -> User | None:
        rotation = await self._rotation_repo.get_current_for_duty(duty_id)
        if not rotation:
            return None
        return await self._user_repo.get_by_id(rotation.assignee_id)

    async def get_history(self, duty_id: int) -> list[Rotation]:
        return await self._rotation_repo.get_history_for_duty(duty_id)

    async def get_duties_by_team(self, team_id: int) -> list[Duty]:
        return await self._duty_repo.get_active_by_team(team_id)
