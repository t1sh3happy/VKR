from __future__ import annotations
import logging

from app.core.events import event_bus, Events

logger = logging.getLogger(__name__)

def setup_event_handlers(analyzer, notifier) -> None:

    async def on_survey_completed(session_id: int, **_) -> None:
        logger.info("Event: survey_completed session_id=%d", session_id)
        try:

            from app.db.session import AsyncSessionFactory
            from app.nlp.analyzer import FeedbackAnalyzer
            async with AsyncSessionFactory() as fresh_db:
                fresh_analyzer = FeedbackAnalyzer(fresh_db)
                report = await fresh_analyzer.analyze_session(session_id)
            if not report:
                logger.info("Analysis returned no report for session %d", session_id)
                return

            logger.info(
                "Analysis done: session=%d avg=%.2f pos=%.0f%% neg=%.0f%% anomaly=%s",
                session_id, report.avg_score or 0,
                (report.positive_ratio or 0) * 100,
                (report.negative_ratio or 0) * 100,
                report.has_anomaly,
            )

            if report.has_anomaly:

                from app.db.session import AsyncSessionFactory
                from app.models import SurveySession, SurveyTemplate
                from sqlalchemy import select

                async with AsyncSessionFactory() as db:
                    result = await db.execute(
                        select(SurveyTemplate.team_id)
                        .join(SurveySession, SurveySession.template_id == SurveyTemplate.id)
                        .where(SurveySession.id == session_id)
                    )
                    team_id = result.scalar_one_or_none()

                await event_bus.publish(
                    Events.ANOMALY_DETECTED,
                    session_id=session_id,
                    reasons=report.anomaly_reasons,
                    team_id=team_id,
                )
        except Exception as e:
            logger.error("on_survey_completed error: %s", e, exc_info=True)

    async def on_anomaly_detected(session_id: int, reasons, team_id=None, **_) -> None:
        logger.warning("Anomaly detected in session %d", session_id)
        try:
            await notifier.notify_anomaly(
                session_id=session_id,
                reasons=reasons,
                team_id=team_id,
            )
        except Exception as e:
            logger.error("on_anomaly_detected error: %s", e)

    async def on_incident_created(incident_id: int, team_id: int, **_) -> None:
        try:
            await notifier.notify_incident_created(
                incident_id=incident_id,
                team_id=team_id,
            )
        except Exception as e:
            logger.error("on_incident_created error: %s", e)

    async def on_incident_updated(incident_id: int, new_status: str,
                                  team_id: int = None, **_) -> None:
        try:
            await notifier.notify_incident_updated(
                incident_id=incident_id,
                new_status=new_status,
                team_id=team_id,
            )
        except Exception as e:
            logger.error("on_incident_updated error: %s", e)

    async def on_rotation_executed(duty_id: int, assignee_id: int,
                                   duty_name: str, **_) -> None:
        try:
            await notifier.notify_rotation(
                duty_id=duty_id,
                assignee_id=assignee_id,
                duty_name=duty_name,
            )
        except Exception as e:
            logger.error("on_rotation_executed error: %s", e)

    async def on_sla_overdue(incident_id: int, title: str, **_) -> None:
        try:
            await notifier.notify_sla_overdue(
                incident_id=incident_id,
                title=title,
            )
        except Exception as e:
            logger.error("on_sla_overdue error: %s", e)

    event_bus.subscribe(Events.SURVEY_COMPLETED,  on_survey_completed)
    event_bus.subscribe(Events.ANOMALY_DETECTED,  on_anomaly_detected)
    event_bus.subscribe(Events.INCIDENT_CREATED,  on_incident_created)
    event_bus.subscribe(Events.INCIDENT_UPDATED,  on_incident_updated)
    event_bus.subscribe(Events.ROTATION_EXECUTED, on_rotation_executed)
    event_bus.subscribe(Events.SLA_OVERDUE,       on_sla_overdue)

    logger.info("Event handlers registered")
