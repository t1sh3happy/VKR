from __future__ import annotations
import logging

from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode
from telegram.error import TelegramError

logger = logging.getLogger(__name__)

class NotificationManager:
    def __init__(self, bot: Bot) -> None:
        self._bot = bot

    async def send(self, chat_id: int, text: str, markup=None) -> bool:
        try:
            await self._bot.send_message(
                chat_id=chat_id,
                text=text,
                parse_mode=ParseMode.HTML,
                reply_markup=markup,
            )
            return True
        except TelegramError as e:
            logger.warning("Telegram send error to %d: %s", chat_id, e)
            return False
        except Exception as e:
            logger.error("Unexpected send error to %d: %s", chat_id, e)
            return False

    async def send_to_team(self, team_id: int, text: str, markup=None,
                           admins_only: bool = False) -> int:
        from app.db.session import AsyncSessionFactory
        from app.repositories.user_repository import UserRepository
        async with AsyncSessionFactory() as db:
            repo = UserRepository(db)
            users = await repo.get_admins_by_team(team_id) if admins_only \
                else await repo.get_active_by_team(team_id)
        sent = 0
        for u in users:
            if await self.send(u.telegram_id, text, markup):
                sent += 1
        return sent

    async def dispatch_survey(self, team_id: int, template_title: str,
                              session_id: int) -> int:
        text = f"📝 <b>Новый опрос: {template_title}</b>\n\nНажмите кнопку, чтобы пройти опрос:"
        markup = InlineKeyboardMarkup([[
            InlineKeyboardButton("📝 Пройти опрос", callback_data="m:survey")
        ]])
        return await self.send_to_team(team_id, text, markup=markup)

    async def remind_unanswered(self, team_id: int, template_title: str,
                                session_id: int) -> int:
        from app.db.session import AsyncSessionFactory
        from app.repositories.user_repository import UserRepository
        from app.services.survey_service import SurveyService
        from app.repositories.survey_repository import SurveyTemplateRepository

        async with AsyncSessionFactory() as db:
            users = await UserRepository(db).get_active_by_team(team_id)

            svc = SurveyService(db)
            sess = await svc._session_repo.get_by_id(session_id)
            if not sess:
                return 0

            template = await SurveyTemplateRepository(db).get_by_id_with_questions(
                sess.template_id
            )
            if not template:
                return 0
            q_count = len(template.questions)

        text = (
            f"🔔 <b>Напоминание</b>\n\n"
            f"Вы ещё не прошли опрос «{template_title}».\n"
            f"Нажмите кнопку, чтобы пройти:"
        )
        markup = InlineKeyboardMarkup([[
            InlineKeyboardButton("📝 Пройти опрос", callback_data="m:survey")
        ]])

        sent = 0
        async with AsyncSessionFactory() as db:
            svc = SurveyService(db)
            for u in users:
                key = await svc.build_respondent_key(
                    u.telegram_id, session_id, template.is_anonymous
                )
                done = await svc.already_answered_session(session_id, key, q_count)
                if not done:
                    if await self.send(u.telegram_id, text, markup):
                        sent += 1
        return sent

    async def notify_anomaly(self, session_id: int, reasons, team_id=None, **_) -> None:
        if not reasons:
            return
        try:
            reason_lines = "\n".join(
                f"  • {r.description} (значение: {r.value:.2f}, порог: {r.threshold:.2f})"
                for r in reasons
            )
        except Exception:
            reason_lines = str(reasons)
        text = (
            f"⚠️ <b>Аномалия в опросе #{session_id}</b>\n\n"
            f"{reason_lines}\n\n"
            f"Откройте дашборд для подробного анализа."
        )
        if team_id:
            await self.send_to_team(team_id, text, admins_only=True)

    async def notify_incident_created(self, incident_id: int, team_id: int, **_) -> None:
        from app.db.session import AsyncSessionFactory
        from app.repositories.incident_repository import IncidentRepository
        try:
            async with AsyncSessionFactory() as db:
                incident = await IncidentRepository(db).get_by_id(incident_id)
                if not incident:
                    return
            pv = incident.priority.value
            emoji = {"low":"🟢","medium":"🟡","high":"🔴","critical":"🚨"}.get(pv,"📌")
            text = (
                f"{emoji} <b>Новый инцидент #{incident.id}</b>\n"
                f"<b>{incident.title}</b>\n\n"
                f"Категория: {incident.category} · Приоритет: {pv}\n"
                f"SLA: {incident.sla_deadline.strftime('%d.%m %H:%M') if incident.sla_deadline else '—'}"
            )
            admins_only = pv not in ("high", "critical")
            await self.send_to_team(team_id, text, admins_only=admins_only)
        except Exception as e:
            logger.error("notify_incident_created error: %s", e)

    async def notify_incident_updated(self, incident_id: int, new_status: str,
                                      team_id=None, **_) -> None:
        if not team_id:
            return
        emoji = {"assigned":"👤","in_progress":"🔧","resolved":"✅","closed":"🔒"}.get(new_status,"📋")
        text = f"{emoji} <b>Инцидент #{incident_id}</b> — статус: <b>{new_status}</b>"
        await self.send_to_team(team_id, text, admins_only=True)

    async def notify_rotation(self, duty_id: int, assignee_id: int,
                              duty_name: str, **_) -> None:
        from app.db.session import AsyncSessionFactory
        from app.repositories.user_repository import UserRepository
        try:
            async with AsyncSessionFactory() as db:
                repo = UserRepository(db)
                assignee = await repo.get_by_id(assignee_id)
                if not assignee:
                    return
                users = await repo.get_active_by_team(assignee.team_id)
            name = assignee.full_name or assignee.username or f"id:{assignee.id}"
            text = f"🔄 <b>Ротация:</b> {duty_name}\nНазначен: <b>{name}</b>"
            for u in users:
                await self.send(u.telegram_id, text)
        except Exception as e:
            logger.error("notify_rotation error: %s", e)

    async def notify_sla_overdue(self, incident_id: int, title: str, **_) -> None:
        from app.db.session import AsyncSessionFactory
        from app.repositories.incident_repository import IncidentRepository
        try:
            async with AsyncSessionFactory() as db:
                inc = await IncidentRepository(db).get_by_id(incident_id)
                if not inc:
                    return
            text = f"🚨 <b>SLA просрочен!</b>\nИнцидент #{incident_id}: {title}"
            await self.send_to_team(inc.team_id, text, admins_only=True)
        except Exception as e:
            logger.error("notify_sla_overdue error: %s", e)

_notifier: "NotificationManager | None" = None

def set_notifier(n: "NotificationManager") -> None:
    global _notifier
    _notifier = n

def get_notifier() -> "NotificationManager | None":
    return _notifier
