from __future__ import annotations

import asyncio
import logging
import re

import uvicorn

from app.api.app import create_app
from app.bot.handlers import build_application
from app.bot.scheduler import SurveyScheduler
from app.core.config import get_settings
from app.core.event_handlers import setup_event_handlers
from app.db.session import create_all_tables, warmup_pool

settings = get_settings()

class TokenFilter(logging.Filter):
    def __init__(self, token: str) -> None:
        super().__init__()
        self._token = token

    def filter(self, record: logging.LogRecord) -> bool:
        if self._token:
            record.msg     = str(record.msg).replace(self._token, "BOT_TOKEN_***")
            record.args    = tuple(
                str(a).replace(self._token, "BOT_TOKEN_***") if isinstance(a, str) else a
                for a in (record.args or ())
            )
        return True

def setup_logging() -> None:
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    token_filter = TokenFilter(settings.telegram_bot_token)
    for handler in logging.root.handlers:
        handler.addFilter(token_filter)

logger = logging.getLogger(__name__)

async def main() -> None:
    setup_logging()

    await create_all_tables()
    await warmup_pool()
    logger.info("Database ready")

    tg_app = build_application(settings.telegram_bot_token)
    bot    = tg_app.bot

    from app.nlp.analyzer import FeedbackAnalyzer
    from app.db.session import AsyncSessionFactory
    async with AsyncSessionFactory() as db:
        analyzer = FeedbackAnalyzer(db)

    from app.bot.notifications import NotificationManager, set_notifier
    notifier = NotificationManager(bot)
    set_notifier(notifier)

    setup_event_handlers(analyzer, notifier)

    scheduler = SurveyScheduler(notifier=notifier)

    import app.bot.scheduler as _sched_module
    _sched_module._scheduler_instance = scheduler
    scheduler.start()
    scheduler.schedule_sla_check()
    await scheduler.load_jobs_from_db()

    fastapi_app = create_app()
    config = uvicorn.Config(
        fastapi_app,
        host=settings.host,
        port=settings.port,
        log_level="warning",
        loop="asyncio",
    )
    server = uvicorn.Server(config)

    logger.info("Starting bot + API server on :%d", settings.port)

    async with tg_app:
        await tg_app.initialize()
        await tg_app.start()
        await asyncio.gather(
            server.serve(),
            tg_app.updater.start_polling(drop_pending_updates=True),
        )
        await tg_app.stop()

    scheduler.shutdown()

if __name__ == "__main__":
    asyncio.run(main())
