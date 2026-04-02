from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import (
    BigInteger, Boolean, DateTime, Enum, Float, ForeignKey,
    Integer, String, Text, func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base

class UserRole(str, enum.Enum):
    ADMIN  = "admin"
    MEMBER = "member"

class QuestionType(str, enum.Enum):
    SCALE           = "scale"
    MULTIPLE_CHOICE = "multiple_choice"
    OPEN_TEXT       = "open_text"

class ScheduleMode(str, enum.Enum):
    DAILY           = "daily"
    WEEKLY          = "weekly"
    CUSTOM_INTERVAL = "custom_interval"
    MANUAL          = "manual"

class SurveyStatus(str, enum.Enum):
    ACTIVE   = "active"
    PAUSED   = "paused"
    ARCHIVED = "archived"

class SessionStatus(str, enum.Enum):
    IN_PROGRESS = "in_progress"
    COMPLETED   = "completed"
    TIMED_OUT   = "timed_out"

class IncidentStatus(str, enum.Enum):
    NEW         = "new"
    ASSIGNED    = "assigned"
    IN_PROGRESS = "in_progress"
    RESOLVED    = "resolved"
    CLOSED      = "closed"

class IncidentPriority(str, enum.Enum):
    LOW      = "low"
    MEDIUM   = "medium"
    HIGH     = "high"
    CRITICAL = "critical"

class RotationAlgorithm(str, enum.Enum):
    CYCLIC     = "cyclic"
    RANDOM     = "random"
    PREFERENCE = "preference"

class Team(Base):
    __tablename__ = "teams"

    id:          Mapped[int]      = mapped_column(Integer, primary_key=True)
    name:        Mapped[str]      = mapped_column(String(200), nullable=False)
    invite_code: Mapped[str|None] = mapped_column(String(20), unique=True, nullable=True)
    created_at:  Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    users:            Mapped[list[User]]           = relationship(back_populates="team", cascade="all, delete-orphan")
    survey_templates: Mapped[list[SurveyTemplate]] = relationship(back_populates="team")
    incidents:        Mapped[list[Incident]]        = relationship(back_populates="team")
    duties:           Mapped[list[Duty]]            = relationship(back_populates="team")

class User(Base):
    __tablename__ = "users"

    id:              Mapped[int]      = mapped_column(Integer, primary_key=True)
    team_id:         Mapped[int]      = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"))
    telegram_id:     Mapped[int]      = mapped_column(BigInteger, unique=True, nullable=False)
    username:        Mapped[str|None] = mapped_column(String(100))
    full_name:       Mapped[str|None] = mapped_column(String(200))
    role:            Mapped[UserRole] = mapped_column(Enum(UserRole), default=UserRole.MEMBER)
    is_active:       Mapped[bool]     = mapped_column(Boolean, default=True)
    hashed_password: Mapped[str|None] = mapped_column(String(200))
    created_at:      Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    team:               Mapped[Team]           = relationship(back_populates="users")
    responses:          Mapped[list[Response]] = relationship(back_populates="user")
    assigned_incidents: Mapped[list[Incident]] = relationship(
        back_populates="assignee", foreign_keys="Incident.assignee_id"
    )

class SurveyTemplate(Base):
    __tablename__ = "survey_templates"

    id:                    Mapped[int]          = mapped_column(Integer, primary_key=True)
    team_id:               Mapped[int]          = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"))
    title:                 Mapped[str]          = mapped_column(String(200), nullable=False)
    description:           Mapped[str|None]     = mapped_column(Text)
    is_anonymous:          Mapped[bool]         = mapped_column(Boolean, default=True)
    status:                Mapped[SurveyStatus] = mapped_column(Enum(SurveyStatus), default=SurveyStatus.ACTIVE)
    schedule_mode:         Mapped[ScheduleMode] = mapped_column(Enum(ScheduleMode))
    schedule_time:         Mapped[str]          = mapped_column(String(5))
    schedule_day_of_week:  Mapped[int|None]     = mapped_column(Integer)
    schedule_interval_days:Mapped[int|None]     = mapped_column(Integer)
    created_at:            Mapped[datetime]     = mapped_column(DateTime, server_default=func.now())
    updated_at:            Mapped[datetime]     = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

    team:      Mapped[Team]           = relationship(back_populates="survey_templates")
    questions: Mapped[list[Question]] = relationship(
        back_populates="template", cascade="all, delete-orphan", order_by="Question.order"
    )
    sessions: Mapped[list[SurveySession]] = relationship(back_populates="template")

class Question(Base):
    __tablename__ = "questions"

    id:           Mapped[int]          = mapped_column(Integer, primary_key=True)
    template_id:  Mapped[int]          = mapped_column(ForeignKey("survey_templates.id", ondelete="CASCADE"))
    order:        Mapped[int]          = mapped_column(Integer, nullable=False)
    text:         Mapped[str]          = mapped_column(String(1000), nullable=False)
    question_type:Mapped[QuestionType] = mapped_column(Enum(QuestionType))
    type_params:  Mapped[str|None]     = mapped_column(Text)
    is_required:  Mapped[bool]         = mapped_column(Boolean, default=True)

    template:  Mapped[SurveyTemplate] = relationship(back_populates="questions")
    responses: Mapped[list[Response]] = relationship(back_populates="question")

class SurveySession(Base):
    __tablename__ = "survey_sessions"

    id:           Mapped[int]           = mapped_column(Integer, primary_key=True)
    template_id:  Mapped[int]           = mapped_column(ForeignKey("survey_templates.id"))
    status:       Mapped[SessionStatus] = mapped_column(Enum(SessionStatus), default=SessionStatus.IN_PROGRESS)
    started_at:   Mapped[datetime]      = mapped_column(DateTime, server_default=func.now())
    completed_at: Mapped[datetime|None] = mapped_column(DateTime)
    timeout_at:   Mapped[datetime|None] = mapped_column(DateTime)

    template: Mapped[SurveyTemplate]  = relationship(back_populates="sessions")
    responses: Mapped[list[Response]] = relationship(back_populates="session")
    analysis: Mapped[AnalysisResult|None] = relationship(back_populates="session", uselist=False)

class Response(Base):
    __tablename__ = "responses"

    id:              Mapped[int]       = mapped_column(Integer, primary_key=True)
    session_id:      Mapped[int]       = mapped_column(ForeignKey("survey_sessions.id", ondelete="CASCADE"))
    question_id:     Mapped[int]       = mapped_column(ForeignKey("questions.id"))
    respondent_key:  Mapped[str]       = mapped_column(String(200), nullable=False)
    user_id:         Mapped[int|None]  = mapped_column(ForeignKey("users.id"))
    numeric_value:   Mapped[float|None]= mapped_column(Float)
    text_value:      Mapped[str|None]  = mapped_column(Text)
    choice_value:    Mapped[str|None]  = mapped_column(String(500))
    answered_at:     Mapped[datetime]  = mapped_column(DateTime, server_default=func.now())

    session:  Mapped[SurveySession] = relationship(back_populates="responses")
    question: Mapped[Question]      = relationship(back_populates="responses")
    user:     Mapped[User|None]     = relationship(back_populates="responses")

class AnalysisResult(Base):
    __tablename__ = "analysis_results"

    id:                   Mapped[int]       = mapped_column(Integer, primary_key=True)
    session_id:           Mapped[int]       = mapped_column(ForeignKey("survey_sessions.id"), unique=True)
    avg_score:            Mapped[float|None]= mapped_column(Float)
    positive_ratio:       Mapped[float|None]= mapped_column(Float)
    neutral_ratio:        Mapped[float|None]= mapped_column(Float)
    negative_ratio:       Mapped[float|None]= mapped_column(Float)
    topics_json:          Mapped[str|None]  = mapped_column(Text)
    keywords_json:        Mapped[str|None]  = mapped_column(Text)
    has_anomaly:          Mapped[bool]      = mapped_column(Boolean, default=False)
    anomaly_reasons_json: Mapped[str|None]  = mapped_column(Text)
    analyzed_at:          Mapped[datetime]  = mapped_column(DateTime, server_default=func.now())

    session: Mapped[SurveySession] = relationship(back_populates="analysis")

class Incident(Base):
    __tablename__ = "incidents"

    id:          Mapped[int]              = mapped_column(Integer, primary_key=True)
    team_id:     Mapped[int]              = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"))
    title:       Mapped[str]              = mapped_column(String(300), nullable=False)
    description: Mapped[str|None]         = mapped_column(Text)
    category:    Mapped[str]              = mapped_column(String(100), nullable=False)
    priority:    Mapped[IncidentPriority] = mapped_column(Enum(IncidentPriority), default=IncidentPriority.MEDIUM)
    status:      Mapped[IncidentStatus]   = mapped_column(Enum(IncidentStatus), default=IncidentStatus.NEW)
    reporter_id: Mapped[int|None]         = mapped_column(ForeignKey("users.id"))
    assignee_id: Mapped[int|None]         = mapped_column(ForeignKey("users.id"))
    sla_deadline:Mapped[datetime|None]    = mapped_column(DateTime)
    created_at:  Mapped[datetime]         = mapped_column(DateTime, server_default=func.now())
    resolved_at: Mapped[datetime|None]    = mapped_column(DateTime)
    closed_at:   Mapped[datetime|None]    = mapped_column(DateTime)

    team:     Mapped[Team]     = relationship(back_populates="incidents")
    assignee: Mapped[User|None]= relationship(back_populates="assigned_incidents", foreign_keys=[assignee_id])
    history:  Mapped[list[IncidentHistory]] = relationship(back_populates="incident", cascade="all, delete-orphan")

class IncidentHistory(Base):
    __tablename__ = "incident_history"

    id:            Mapped[int]      = mapped_column(Integer, primary_key=True)
    incident_id:   Mapped[int]      = mapped_column(ForeignKey("incidents.id", ondelete="CASCADE"))
    changed_by_id: Mapped[int|None] = mapped_column(ForeignKey("users.id"))
    old_status:    Mapped[str|None] = mapped_column(String(50))
    new_status:    Mapped[str]      = mapped_column(String(50), nullable=False)
    comment:       Mapped[str|None] = mapped_column(Text)
    changed_at:    Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    incident: Mapped[Incident] = relationship(back_populates="history")

class Duty(Base):
    __tablename__ = "duties"

    id:                  Mapped[int]              = mapped_column(Integer, primary_key=True)
    team_id:             Mapped[int]              = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"))
    name:                Mapped[str]              = mapped_column(String(200), nullable=False)
    description:         Mapped[str|None]         = mapped_column(Text)
    algorithm:           Mapped[RotationAlgorithm]= mapped_column(Enum(RotationAlgorithm), default=RotationAlgorithm.CYCLIC)
    schedule_mode:       Mapped[ScheduleMode]     = mapped_column(Enum(ScheduleMode), default=ScheduleMode.WEEKLY)
    schedule_day_of_week:Mapped[int|None]         = mapped_column(Integer)
    current_index:       Mapped[int]              = mapped_column(Integer, default=0)
    is_active:           Mapped[bool]             = mapped_column(Boolean, default=True)
    created_at:          Mapped[datetime]         = mapped_column(DateTime, server_default=func.now())

    team:      Mapped[Team]           = relationship(back_populates="duties")
    rotations: Mapped[list[Rotation]] = relationship(back_populates="duty", cascade="all, delete-orphan")

class Rotation(Base):
    __tablename__ = "rotations"

    id:          Mapped[int]      = mapped_column(Integer, primary_key=True)
    duty_id:     Mapped[int]      = mapped_column(ForeignKey("duties.id", ondelete="CASCADE"))
    assignee_id: Mapped[int]      = mapped_column(ForeignKey("users.id"))
    assigned_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    valid_until: Mapped[datetime|None] = mapped_column(DateTime)
    is_current:  Mapped[bool]     = mapped_column(Boolean, default=True)

    duty:     Mapped[Duty] = relationship(back_populates="rotations")
    assignee: Mapped[User] = relationship()
