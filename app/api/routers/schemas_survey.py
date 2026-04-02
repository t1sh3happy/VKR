from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.models.models import QuestionType, ScheduleMode, SurveyStatus, SessionStatus

class QuestionCreate(BaseModel):
    order: int = Field(..., ge=1)
    text: str = Field(..., min_length=1, max_length=1000)
    question_type: QuestionType
    type_params: dict[str, Any] | None = None
    is_required: bool = True

class QuestionResponse(QuestionCreate):
    id: int

    class Config:
        from_attributes = True

class ScheduleConfig(BaseModel):
    mode: ScheduleMode
    time: str = Field(..., description="HH:MM")
    day_of_week: int | None = Field(None, ge=0, le=6)
    interval_days: int | None = Field(None, ge=1)

    @field_validator("time")
    @classmethod
    def validate_time(cls, v: str) -> str:
        if not re.match(r"^\d{2}:\d{2}$", v):
            raise ValueError("Время должно быть в формате HH:MM")
        return v

class SurveyTemplateCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str | None = Field(None, max_length=2000)
    is_anonymous: bool = True
    questions: list[QuestionCreate] = Field(..., min_length=1)
    schedule: ScheduleConfig

class SurveyTemplateUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    is_anonymous: bool | None = None
    status: SurveyStatus | None = None
    schedule: ScheduleConfig | None = None

class SurveyTemplateResponse(BaseModel):
    id: int
    team_id: int
    title: str
    description: str | None
    is_anonymous: bool
    status: SurveyStatus
    schedule_mode: ScheduleMode
    schedule_time: str
    schedule_day_of_week: int | None
    schedule_interval_days: int | None
    questions: list[QuestionResponse]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class SessionResponse(BaseModel):
    id: int
    template_id: int
    status: SessionStatus
    started_at: datetime
    completed_at: datetime | None

    class Config:
        from_attributes = True

class SubmitResponse(BaseModel):
    question_id: int
    numeric_value: float | None = None
    text_value: str | None = Field(None, max_length=3000)
    choice_value: str | None = None
