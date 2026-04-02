from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_admin
from app.api.routers.schemas_other import (
    IncidentCreate, IncidentResponse, IncidentTransition
)
from app.core.events import event_bus, Events
from app.db.session import get_async_session
from app.models import User
from app.services.incident_service import IncidentService

router = APIRouter(prefix="/api/incidents", tags=["incidents"])

def _svc(session: AsyncSession = Depends(get_async_session)) -> IncidentService:
    return IncidentService(session)

@router.post("/", response_model=IncidentResponse, status_code=status.HTTP_201_CREATED)
async def create_incident(
    data: IncidentCreate,
    svc: IncidentService = Depends(_svc),
    current_user: User = Depends(get_current_user),
):
    incident = await svc.create(
        team_id=current_user.team_id,
        data=data,
        reporter_id=current_user.id,
    )
    await event_bus.publish(
        Events.INCIDENT_CREATED,
        incident_id=incident.id,
        team_id=incident.team_id,
    )
    return incident

@router.get("/", response_model=list[IncidentResponse])
async def list_incidents(
    svc: IncidentService = Depends(_svc),
    current_user: User = Depends(get_current_user),
):
    return await svc.get_by_team(current_user.team_id)

@router.get("/{incident_id}", response_model=IncidentResponse)
async def get_incident(
    incident_id: int,
    svc: IncidentService = Depends(_svc),
    current_user: User = Depends(get_current_user),
):
    incident = await svc._repo.get_by_id(incident_id)
    if not incident or incident.team_id != current_user.team_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Инцидент не найден")
    return incident

@router.post("/{incident_id}/transition", response_model=IncidentResponse)
async def transition_incident(
    incident_id: int,
    data: IncidentTransition,
    svc: IncidentService = Depends(_svc),
    current_user: User = Depends(get_current_user),
):
    try:
        incident = await svc.transition(
            incident_id=incident_id,
            new_status=data.new_status,
            changed_by_id=current_user.id,
            comment=data.comment,
        )
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))

    await event_bus.publish(
        Events.INCIDENT_UPDATED,
        incident_id=incident.id,
        new_status=incident.status.value,
    )
    return incident

@router.post("/{incident_id}/assign", response_model=IncidentResponse)
async def assign_incident(
    incident_id: int,
    assignee_id: int,
    svc: IncidentService = Depends(_svc),
    current_user: User = Depends(require_admin),
):
    try:
        return await svc.assign(incident_id, assignee_id)
    except ValueError as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(e))
