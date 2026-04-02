from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.models.models import (
    IncidentPriority, IncidentStatus,
    RotationAlgorithm, ScheduleMode, UserRole,
)

class UserCreate(BaseModel):
    telegram_id: int
    username: str | None = None
    full_name: str | None = None
    role: UserRole = UserRole.MEMBER
    password: str | None = None

class UserResponse(BaseModel):
    id: int
    team_id: int
    telegram_id: int
    username: str | None
    full_name: str | None
    role: UserRole
    is_active: bool

    class Config:
        from_attributes = True

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"

class LoginRequest(BaseModel):
    telegram_id: int
    password: str

class IncidentCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)
    description: str | None = Field(None, max_length=5000)
    category: str = Field(..., min_length=1, max_length=100)
    priority: IncidentPriority = IncidentPriority.MEDIUM

class IncidentUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    category: str | None = None
    priority: IncidentPriority | None = None
    assignee_id: int | None = None

class IncidentTransition(BaseModel):
    new_status: IncidentStatus
    comment: str | None = None

class IncidentResponse(BaseModel):
    id: int
    team_id: int
    title: str
    description: str | None
    category: str
    priority: IncidentPriority
    status: IncidentStatus
    reporter_id: int | None
    assignee_id: int | None
    sla_deadline: datetime | None
    created_at: datetime
    resolved_at: datetime | None
    closed_at: datetime | None

    class Config:
        from_attributes = True

class DutyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = None
    algorithm: RotationAlgorithm = RotationAlgorithm.CYCLIC
    schedule_mode: ScheduleMode = ScheduleMode.WEEKLY
    schedule_day_of_week: int | None = Field(None, ge=0, le=6)

class DutyResponse(BaseModel):
    id: int
    team_id: int
    name: str
    description: str | None
    algorithm: RotationAlgorithm
    schedule_mode: ScheduleMode
    schedule_day_of_week: int | None
    is_active: bool
    current_index: int
    created_at: datetime

    class Config:
        from_attributes = True

class RotationResponse(BaseModel):
    id: int
    duty_id: int
    assignee_id: int
    assigned_at: datetime
    valid_until: datetime | None
    is_current: bool

    class Config:
        from_attributes = True
