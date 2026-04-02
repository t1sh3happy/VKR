from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_admin
from app.api.routers.schemas_survey import (
    SurveyTemplateCreate, SurveyTemplateResponse, SessionResponse
)
from app.db.session import get_async_session
from app.models import User
from app.services.survey_service import SurveyService

router = APIRouter(prefix="/api/surveys", tags=["surveys"])

def _svc(session: AsyncSession = Depends(get_async_session)) -> SurveyService:
    return SurveyService(session)

@router.post("/", response_model=SurveyTemplateResponse, status_code=status.HTTP_201_CREATED)
async def create_survey(
    data: SurveyTemplateCreate,
    svc: SurveyService = Depends(_svc),
    current_user: User = Depends(require_admin),
):
    return await svc.create_survey(current_user.team_id, data)

@router.get("/", response_model=list[SurveyTemplateResponse])
async def list_surveys(
    svc: SurveyService = Depends(_svc),
    current_user: User = Depends(get_current_user),
):
    from app.repositories import SurveyTemplateRepository
    repo = SurveyTemplateRepository(svc._session)
    return await repo.get_all_by_team(current_user.team_id)

@router.get("/{survey_id}", response_model=SurveyTemplateResponse)
async def get_survey(
    survey_id: int,
    svc: SurveyService = Depends(_svc),
    current_user: User = Depends(get_current_user),
):
    template = await svc.get_survey(survey_id)
    if not template:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Опрос не найден")
    if template.team_id != current_user.team_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Нет доступа")
    return template

@router.post("/{survey_id}/start", response_model=SessionResponse)
async def start_session(
    survey_id: int,
    svc: SurveyService = Depends(_svc),
    current_user: User = Depends(require_admin),
):
    template = await svc.get_survey(survey_id)
    if not template or template.team_id != current_user.team_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Опрос не найден")
    sess = await svc.start_session(survey_id)
    return sess

@router.delete("/{survey_id}", status_code=status.HTTP_204_NO_CONTENT)
async def archive_survey(
    survey_id: int,
    svc: SurveyService = Depends(_svc),
    current_user: User = Depends(require_admin),
):
    template = await svc.get_survey(survey_id)
    if not template or template.team_id != current_user.team_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Опрос не найден")
    await svc.archive_survey(survey_id)
