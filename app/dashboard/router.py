from __future__ import annotations

import json
from datetime import datetime, timezone
from collections import defaultdict

from fastapi import APIRouter, Depends, Request, HTTPException, status
from fastapi.responses import HTMLResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.models import (
    AnalysisResult, Incident, IncidentStatus, Rotation, Duty,
    SurveySession, SurveyTemplate, SessionStatus, Team, User,
)
from app.dashboard import charts

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

def _check_auth(request: Request) -> None:
    from app.core.config import get_settings
    token = get_settings().dashboard_token
    if not token:
        return

    q_token = request.query_params.get("token", "")

    auth_header = request.headers.get("Authorization", "")
    bearer = auth_header.replace("Bearer ", "").strip()

    if q_token == token or bearer == token:
        return

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Доступ закрыт. Передайте ?token=ваш_токен",
    )

import pathlib
TEMPLATES_DIR = pathlib.Path(__file__).parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

async def _get_team(session: AsyncSession, team_id: int) -> Team | None:
    return await session.get(Team, team_id)

@router.get("/", response_class=HTMLResponse)
async def overview(
    request: Request,
    team_id: int = 1,
    session: AsyncSession = Depends(get_async_session),
):
    _check_auth(request)
    team = await _get_team(session, team_id)
    team_name = team.name if team else "Команда"

    r1 = await session.execute(
        select(func.count(SurveySession.id))
        .join(SurveyTemplate)
        .where(SurveyTemplate.team_id == team_id,
               SurveySession.status == SessionStatus.COMPLETED)
    )
    completed_surveys = r1.scalar() or 0

    r2 = await session.execute(
        select(AnalysisResult)
        .join(SurveySession).join(SurveyTemplate)
        .where(SurveyTemplate.team_id == team_id)
        .order_by(AnalysisResult.analyzed_at.desc())
        .limit(20)
    )
    analyses = r2.scalars().all()

    r3 = await session.execute(
        select(func.count(Incident.id))
        .where(Incident.team_id == team_id,
               Incident.status.notin_([IncidentStatus.RESOLVED, IncidentStatus.CLOSED]))
    )
    open_incidents = r3.scalar() or 0

    anomaly_analyses = [a for a in analyses if a.has_anomaly]
    anomaly_count = len(anomaly_analyses)

    scores = [a.avg_score for a in analyses if a.avg_score]
    avg_score = sum(scores) / len(scores) if scores else 0.0

    trend_dates = [a.analyzed_at.strftime("%d.%m") for a in reversed(analyses[:10])]
    trend_scores = [round(a.avg_score or 0, 2) for a in reversed(analyses[:10])]

    last = analyses[0] if analyses else None
    pos = last.positive_ratio if last else 0.34
    neu = last.neutral_ratio if last else 0.33
    neg = last.negative_ratio if last else 0.33

    anomaly_data = []
    for a in anomaly_analyses[:5]:
        reasons = json.loads(a.anomaly_reasons_json) if a.anomaly_reasons_json else []
        anomaly_data.append({
            "session_id": a.session_id,
            "analyzed_at": a.analyzed_at,
            "reasons": reasons,
        })

    return templates.TemplateResponse("overview.html", {
        "request": request,
        "active": "overview",
        "team_name": team_name,
        "metrics": {
            "completed_surveys": completed_surveys,
            "avg_score": avg_score,
            "open_incidents": open_incidents,
            "anomaly_count": anomaly_count,
        },
        "anomalies": anomaly_data,
        "trend_chart": charts.trend_chart(trend_dates, trend_scores),
        "sentiment_chart": charts.sentiment_pie(pos, neu, neg),
    })

@router.get("/analysis", response_class=HTMLResponse)
async def analysis_page(
    request: Request,
    team_id: int = 1,
    session: AsyncSession = Depends(get_async_session),
):
    _check_auth(request)
    r = await session.execute(
        select(AnalysisResult)
        .join(SurveySession).join(SurveyTemplate)
        .where(SurveyTemplate.team_id == team_id)
        .order_by(AnalysisResult.analyzed_at.desc())
        .limit(12)
    )
    analyses = r.scalars().all()

    dates      = [a.analyzed_at.strftime("%d.%m") for a in reversed(analyses)]
    pos_vals   = [round((a.positive_ratio or 0) * 100, 1) for a in reversed(analyses)]
    neu_vals   = [round((a.neutral_ratio  or 0) * 100, 1) for a in reversed(analyses)]
    neg_vals   = [round((a.negative_ratio or 0) * 100, 1) for a in reversed(analyses)]

    last = analyses[0] if analyses else None

    kw_words, kw_scores = [], []
    topics = []
    total_docs = 1
    if last:
        if last.keywords_json:
            kw_data = json.loads(last.keywords_json)[:10]
            kw_words  = [k["word"] for k in kw_data]
            kw_scores = [k["score"] for k in kw_data]
        if last.topics_json:
            topics = json.loads(last.topics_json)
            total_docs = max(sum(t.get("doc_count", 1) for t in topics), 1)

    pos = last.positive_ratio if last else 0.0
    neu = last.neutral_ratio  if last else 1.0
    neg = last.negative_ratio if last else 0.0

    return templates.TemplateResponse("analysis.html", {
        "request": request,
        "active": "analysis",
        "sentiment_time_chart": charts.sentiment_time_chart(dates, pos_vals, neu_vals, neg_vals),
        "pie_chart": charts.sentiment_pie(pos, neu, neg),
        "keywords_chart": charts.keywords_bar(kw_words, kw_scores),
        "topics": topics,
        "total_docs": total_docs,
        "text_responses": [],
    })

@router.get("/incidents", response_class=HTMLResponse)
async def incidents_page(
    request: Request,
    team_id: int = 1,
    session: AsyncSession = Depends(get_async_session),
):
    _check_auth(request)
    now = datetime.now(timezone.utc)
    r = await session.execute(
        select(Incident).where(Incident.team_id == team_id)
        .order_by(Incident.created_at.desc())
    )
    incidents = r.scalars().all()

    status_counts:   dict[str, int] = defaultdict(int)
    priority_counts: dict[str, int] = defaultdict(int)
    for inc in incidents:
        status_counts[inc.status.value]   += 1
        priority_counts[inc.priority.value] += 1

    open_incidents = []
    for inc in incidents:
        if inc.status not in (IncidentStatus.RESOLVED, IncidentStatus.CLOSED):
            is_overdue = (inc.sla_deadline and inc.sla_deadline.replace(tzinfo=timezone.utc) < now)
            open_incidents.append({**inc.__dict__, "is_overdue": is_overdue,
                                   "sla_deadline": inc.sla_deadline,
                                   "id": inc.id, "title": inc.title,
                                   "category": inc.category,
                                   "priority": inc.priority.value,
                                   "status": inc.status.value})

    return templates.TemplateResponse("incidents.html", {
        "request": request,
        "active": "incidents",
        "open_incidents": open_incidents,
        "status_chart": charts.incidents_status_bar(
            list(status_counts.keys()), list(status_counts.values())),
        "priority_chart": charts.incidents_priority_pie(
            list(priority_counts.keys()), list(priority_counts.values())),
        "timeline_chart": charts.incidents_timeline([], [], []),
    })

@router.get("/rotations", response_class=HTMLResponse)
async def rotations_page(
    request: Request,
    team_id: int = 1,
    session: AsyncSession = Depends(get_async_session),
):
    _check_auth(request)
    from app.services.rotation_service import RotationService
    from app.db.session import AsyncSessionFactory

    r = await session.execute(
        select(Duty).where(Duty.team_id == team_id, Duty.is_active.is_(True))
    )
    duties_db = r.scalars().all()

    duties_display = []
    fairness_names: list[str] = []
    fairness_counts: list[int] = []

    for duty in duties_db:

        r2 = await session.execute(
            select(Rotation).where(
                Rotation.duty_id == duty.id, Rotation.is_current.is_(True)
            )
        )
        current_rot = r2.scalar_one_or_none()
        assignee_name = "Не назначен"
        if current_rot:
            user = await session.get(User, current_rot.assignee_id)
            assignee_name = user.full_name or user.username or f"id:{user.id}" if user else "?"

        duties_display.append({
            "id": duty.id, "name": duty.name,
            "algorithm": duty.algorithm.value,
            "schedule_mode": duty.schedule_mode.value,
            "assignee_name": assignee_name,
        })

    r3 = await session.execute(
        select(Rotation)
        .join(Duty)
        .where(Duty.team_id == team_id)
        .order_by(Rotation.assigned_at.desc())
        .limit(20)
    )
    rotations_db = r3.scalars().all()

    rotation_history = []
    assignee_load: dict[str, int] = defaultdict(int)
    for rot in rotations_db:
        duty = await session.get(Duty, rot.duty_id)
        user = await session.get(User, rot.assignee_id)
        name = user.full_name or user.username or f"id:{user.id}" if user else "?"
        rotation_history.append({
            "duty_name": duty.name if duty else "?",
            "assignee_name": name,
            "assigned_at": rot.assigned_at,
        })
        assignee_load[name] += 1

    fairness_names  = list(assignee_load.keys())
    fairness_counts = list(assignee_load.values())

    return templates.TemplateResponse("rotations.html", {
        "request": request,
        "active": "rotations",
        "duties": duties_display,
        "rotation_history": rotation_history,
        "fairness_chart": charts.rotation_fairness_bar(fairness_names, fairness_counts),
    })

@router.get("/report/pdf")
async def export_pdf(
    team_id: int = 1,
    session: AsyncSession = Depends(get_async_session),
):
    try:
        from weasyprint import HTML as WeasyprintHTML
    except ImportError:
        raise HTTPException(500, "weasyprint не установлен")

    r = await session.execute(
        select(AnalysisResult)
        .join(SurveySession).join(SurveyTemplate)
        .where(SurveyTemplate.team_id == team_id)
        .order_by(AnalysisResult.analyzed_at.desc())
        .limit(10)
    )
    analyses = r.scalars().all()

    rows = "".join(
        f"<tr><td>#{a.session_id}</td>"
        f"<td>{a.analyzed_at.strftime('%d.%m.%Y')}</td>"
        f"<td>{a.avg_score:.2f}</td>"
        f"<td>{'⚠' if a.has_anomaly else '✓'}</td></tr>"
        for a in analyses
    )

    html = f"""
    <html><head><meta charset='utf-8'>
    <style>body{{font-family:Arial;font-size:12pt}}
    table{{width:100%;border-collapse:collapse}}
    th,td{{border:1px solid
    </head><body>
    <h2>Отчёт по обратной связи</h2>
    <p>Сформирован: {datetime.now().strftime('%d.%m.%Y %H:%M')}</p>
    <table><thead><tr><th>Опрос</th><th>Дата</th><th>Ср. оценка</th><th>Аномалия</th></tr></thead>
    <tbody>{rows}</tbody></table>
    </body></html>"""

    pdf_bytes = WeasyprintHTML(string=html).write_pdf()
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=feedback_report.pdf"},
    )
