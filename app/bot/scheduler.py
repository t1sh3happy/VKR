from __future__ import annotations
import logging
from datetime import datetime, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.core.events import event_bus, Events
from app.db.session import AsyncSessionFactory
from app.models import ScheduleMode

logger = logging.getLogger(__name__)

class SurveyScheduler:
    def __init__(self, notifier=None) -> None:
        self._scheduler = AsyncIOScheduler(timezone="Europe/Moscow")
        self._notifier  = notifier

    def start(self) -> None:
        self._scheduler.start()
        logger.info("Scheduler started")

    def shutdown(self) -> None:
        self._scheduler.shutdown(wait=False)

    async def load_jobs_from_db(self) -> None:
        from app.models import SurveyTemplate, SurveyStatus, Duty
        async with AsyncSessionFactory() as db:
            from sqlalchemy import select
            r1 = await db.execute(
                select(SurveyTemplate).where(SurveyTemplate.status == SurveyStatus.ACTIVE)
            )
            templates = r1.scalars().all()
            for t in templates:
                self.schedule_survey(
                    t.id, t.team_id, t.title,
                    t.schedule_mode, t.schedule_time,
                    t.schedule_day_of_week, t.schedule_interval_days,
                )
            r2 = await db.execute(select(Duty).where(Duty.is_active.is_(True)))
            duties = r2.scalars().all()
            for d in duties:
                self.schedule_rotation(d.id, d.name, d.schedule_mode, d.schedule_day_of_week)

        logger.info("Loaded %d survey jobs and %d rotation jobs",
                    len(templates), len(duties))

    def schedule_survey(
        self, template_id: int, team_id: int, title: str,
        mode: ScheduleMode, time_str: str,
        day_of_week: int | None, interval_days: int | None,
    ) -> None:
        if mode == ScheduleMode.MANUAL:
            return
        job_id = f"survey_{template_id}"
        hour, minute = map(int, (time_str or "10:00").split(":"))
        if mode == ScheduleMode.DAILY:
            trigger = CronTrigger(hour=hour, minute=minute)
        elif mode == ScheduleMode.WEEKLY:
            trigger = CronTrigger(day_of_week=day_of_week or 4, hour=hour, minute=minute)
        elif mode == ScheduleMode.CUSTOM_INTERVAL:
            trigger = IntervalTrigger(days=interval_days or 1)
        else:
            return
        self._scheduler.add_job(
            self._trigger_survey, trigger=trigger, id=job_id,
            kwargs={"template_id": template_id, "team_id": team_id, "title": title},
            replace_existing=True,
        )

    def schedule_rotation(
        self, duty_id: int, duty_name: str,
        mode: ScheduleMode, day_of_week: int | None,
    ) -> None:
        if mode == ScheduleMode.MANUAL:
            return
        job_id = f"rotation_{duty_id}"
        if mode == ScheduleMode.WEEKLY:
            trigger = CronTrigger(day_of_week=day_of_week or 0, hour=9, minute=0)
        elif mode == ScheduleMode.DAILY:
            trigger = CronTrigger(hour=9, minute=0)
        else:
            return
        self._scheduler.add_job(
            self._trigger_rotation, trigger=trigger, id=job_id,
            kwargs={"duty_id": duty_id, "duty_name": duty_name},
            replace_existing=True,
        )

    def schedule_sla_check(self) -> None:
        self._scheduler.add_job(
            self._check_sla,
            trigger=IntervalTrigger(minutes=30),
            id="sla_check", replace_existing=True,
        )

    def schedule_reminder(self, session_id: int, team_id: int,
                          title: str, delay_hours: int = 4) -> None:
        job_id = f"reminder_{session_id}"

        if self._scheduler.get_job(job_id):
            return
        run_at = datetime.now() + timedelta(hours=delay_hours)
        self._scheduler.add_job(
            self._trigger_reminder,
            trigger="date",
            run_date=run_at,
            id=job_id,
            kwargs={"session_id": session_id, "team_id": team_id, "title": title},
            replace_existing=True,
        )
        logger.info("Reminder scheduled for session %d in %dh", session_id, delay_hours)

    async def _trigger_survey(self, template_id: int, team_id: int, title: str) -> None:
        from app.services.survey_service import SurveyService
        try:
            async with AsyncSessionFactory() as db:
                svc = SurveyService(db)
                session = await svc.admin_start_new_session(template_id)
                await db.commit()
            if self._notifier:
                sent = await self._notifier.dispatch_survey(team_id, title, session.id)
                logger.info("Survey dispatched to %d users", sent)

                self.schedule_reminder(session.id, team_id, title, delay_hours=4)
        except Exception as e:
            logger.error("_trigger_survey error: %s", e)

    async def _trigger_reminder(self, session_id: int, team_id: int, title: str) -> None:
        if not self._notifier:
            return
        try:
            sent = await self._notifier.remind_unanswered(team_id, title, session_id)
            logger.info("Reminder sent to %d unanswered users for session %d",
                        sent, session_id)
        except Exception as e:
            logger.error("_trigger_reminder error: %s", e)

    async def _trigger_rotation(self, duty_id: int, duty_name: str) -> None:
        from app.services.rotation_service import RotationService
        try:
            async with AsyncSessionFactory() as db:
                svc = RotationService(db)
                rotation = await svc.execute_rotation(duty_id)
                await db.commit()
            await event_bus.publish(
                Events.ROTATION_EXECUTED,
                duty_id=duty_id, assignee_id=rotation.assignee_id, duty_name=duty_name,
            )
        except Exception as e:
            logger.error("_trigger_rotation error: %s", e)

    async def _check_sla(self) -> None:
        from app.services.incident_service import IncidentService
        try:
            async with AsyncSessionFactory() as db:
                overdue = await IncidentService(db).check_overdue()
            for inc in overdue:
                await event_bus.publish(
                    Events.SLA_OVERDUE, incident_id=inc.id, title=inc.title,
                )
        except Exception as e:
            logger.error("_check_sla error: %s", e)

_scheduler_instance: "SurveyScheduler | None" = None
