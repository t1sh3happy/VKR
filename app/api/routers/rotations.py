from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_admin
from app.api.routers.schemas_other import DutyCreate, DutyResponse, RotationResponse
from app.core.events import event_bus, Events
from app.db.session import get_async_session
from app.models import User
from app.services.rotation_service import RotationService

router = APIRouter(prefix="/api/rotations", tags=["rotations"])

def _svc(session: AsyncSession = Depends(get_async_session)) -> RotationService:
    return RotationService(session)

@router.post("/duties", response_model=DutyResponse, status_code=status.HTTP_201_CREATED)
async def create_duty(
    data: DutyCreate,
    svc: RotationService = Depends(_svc),
    current_user: User = Depends(require_admin),
):
    return await svc.create_duty(current_user.team_id, data)

@router.get("/duties", response_model=list[DutyResponse])
async def list_duties(
    svc: RotationService = Depends(_svc),
    current_user: User = Depends(get_current_user),
):
    return await svc.get_duties_by_team(current_user.team_id)

@router.post("/duties/{duty_id}/rotate", response_model=RotationResponse)
async def manual_rotate(
    duty_id: int,
    svc: RotationService = Depends(_svc),
    current_user: User = Depends(require_admin),
):
    try:
        rotation = await svc.execute_rotation(duty_id)
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))

    duty = await svc._duty_repo.get_by_id(duty_id)
    await event_bus.publish(
        Events.ROTATION_EXECUTED,
        duty_id=duty_id,
        assignee_id=rotation.assignee_id,
        duty_name=duty.name if duty else "—",
    )
    return rotation

@router.get("/duties/{duty_id}/history", response_model=list[RotationResponse])
async def rotation_history(
    duty_id: int,
    svc: RotationService = Depends(_svc),
    current_user: User = Depends(get_current_user),
):
    return await svc.get_history(duty_id)
