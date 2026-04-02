from __future__ import annotations

import json
import logging

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.db.session import AsyncSessionFactory

logger = logging.getLogger(__name__)

S_NONE        = None
S_SURVEY      = "survey"
S_INC_TITLE   = "inc_title"
S_INC_CAT     = "inc_cat"
S_INC_PRI     = "inc_pri"
S_TEAM_CREATE = "team_create"
S_TEAM_JOIN   = "team_join"
S_TEAM_RENAME = "team_rename"
S_CS_TITLE    = "cs_title"
S_CS_Q_TEXT   = "cs_q_text"
S_CS_Q_OPTS   = "cs_q_opts"

async def _get_user(tg_id: int):
    from app.repositories.user_repository import UserRepository
    async with AsyncSessionFactory() as s:
        return await UserRepository(s).get_by_telegram_id(tg_id)

async def _get_first_active_survey(team_id: int):
    from app.repositories.survey_repository import SurveyTemplateRepository
    async with AsyncSessionFactory() as s:
        templates = await SurveyTemplateRepository(s).get_active_by_team(team_id)
        return templates[0] if templates else None

def _state(ctx: ContextTypes.DEFAULT_TYPE) -> str | None:
    return ctx.user_data.get("state")

def _set_state(ctx: ContextTypes.DEFAULT_TYPE, state) -> None:
    ctx.user_data["state"] = state

def _reset(ctx: ContextTypes.DEFAULT_TYPE) -> None:
    ctx.user_data.clear()

def _kb(*rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(list(rows))

def _btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text, callback_data=data)

def _back(data: str = "m:back") -> InlineKeyboardMarkup:
    return _kb([_btn("◀️ Назад в меню", data)])

async def _send(message, text: str, markup=None) -> None:
    try:
        await message.reply_text(
            text, parse_mode="HTML",
            reply_markup=markup,
        )
    except Exception as e:
        logger.error("send error: %s", e)

async def _safe_edit_menu(query, text: str, markup=None) -> None:
    try:
        await query.edit_message_text(text, parse_mode="HTML", reply_markup=markup)
    except Exception:
        try:
            await query.message.reply_text(text, parse_mode="HTML", reply_markup=markup)
        except Exception as e:
            logger.error("safe_edit_menu error: %s", e)

async def _edit_markup(query, markup=None) -> None:
    try:
        await query.edit_message_reply_markup(reply_markup=markup)
    except Exception:
        pass

async def _show_menu(update: Update, db_user) -> None:
    is_admin = db_user.role.value == "admin"
    name     = db_user.full_name or "участник"

    if is_admin:
        text = f"👑 <b>Панель администратора</b>\nПривет, {name}!\n\nВыберите действие:"
        markup = _kb(
            [_btn("📝 Опросы",                 "m:surveys_menu"),
             _btn("📊 Статистика",             "m:stats")],
            [_btn("🔴 Инциденты",              "m:incidents"),
             _btn("➕ Новый инцидент",         "m:incident")],
            [_btn("🔄 Дежурства",              "m:duty"),
             _btn("👥 Управление командой",    "m:team")],
            [_btn("🌐 Открыть дашборд",        "m:dashboard")],
        )
    else:
        text = f"👋 <b>Привет, {name}!</b>\n\nВыберите действие:"
        markup = _kb(
            [_btn("📝 Пройти опрос",         "m:survey"),
             _btn("📊 Статистика",           "m:stats")],
            [_btn("🔴 Новый инцидент",       "m:incident"),
             _btn("🔄 Кто дежурит?",         "m:duty")],
            [_btn("📋 Все инциденты",        "m:incidents")],
        )

    if update.callback_query:
        try:
            await update.callback_query.edit_message_text(
                text, parse_mode="HTML", reply_markup=markup
            )
        except Exception:
            await _send(update.callback_query.message, text, markup)
    else:
        await _send(update.message, text, markup)

async def _show_welcome(update: Update) -> None:
    text = (
        "👋 <b>Добро пожаловать в Team Feedback!</b>\n\n"
        "Система сбора обратной связи для команд.\n\n"
        "Выберите действие:"
    )
    markup = _kb(
        [_btn("🏗 Создать команду", "onboard:create")],
        [_btn("🔑 Войти по коду",   "onboard:join")],
    )
    if update.callback_query:
        try:
            await update.callback_query.edit_message_text(
                text, parse_mode="HTML", reply_markup=markup
            )
        except Exception:
            await _send(update.callback_query.message, text, markup)
    else:
        await _send(update.message, text, markup)

async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    _reset(ctx)
    db_user = await _get_user(update.effective_user.id)
    if db_user and db_user.is_active:
        await _show_menu(update, db_user)
    else:
        await _show_welcome(update)

async def cmd_help(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    db_user = await _get_user(update.effective_user.id)
    if db_user and db_user.is_active:
        await _show_menu(update, db_user)
    else:
        await _show_welcome(update)

async def cmd_cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    had_state = _state(ctx) is not None
    _reset(ctx)
    if had_state:
        await _send(update.message, "❌ Действие отменено.")
    db_user = await _get_user(update.effective_user.id)
    if db_user:
        await _show_menu(update, db_user)
    else:
        await _show_welcome(update)

async def cb_onboard(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    query  = update.callback_query
    await query.answer()
    action = query.data.split(":")[1]
    await _edit_markup(query)

    if action == "create":
        _reset(ctx)
        _set_state(ctx, S_TEAM_CREATE)
        await _send(query.message,
                    "🏗 <b>Создание команды</b>\n\nВведите название команды:")

    elif action == "join":
        _reset(ctx)
        _set_state(ctx, S_TEAM_JOIN)
        await _send(query.message,
                    "🔑 <b>Вход в команду</b>\n\nВведите инвайт-код от администратора:")

async def cb_menu(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    query   = update.callback_query
    await query.answer()
    action  = query.data.split(":")[1]
    db_user = await _get_user(update.effective_user.id)

    if not db_user or not db_user.is_active:
        await query.answer(
            "Вы не состоите в команде. Нажмите /start чтобы войти.",
            show_alert=True
        )
        return

    if action == "back" and _state(ctx) == S_SURVEY:
        await query.answer(
            "Опрос активен. Используйте /cancel для отмены.", show_alert=True
        )
        return

    if action == "back":
        _reset(ctx)
        await _show_menu(update, db_user)
        return

    if action == "survey":
        await _edit_markup(query)

        if _state(ctx) and _state(ctx).startswith("cs_"):
            await _send(query.message,
                        "⚠️ Вы создаёте опрос. Отмените его командой /cancel.")
            return
        _reset(ctx)
        await _do_start_survey(query.message, ctx, db_user)
        return

    if action == "stats":
        await _edit_markup(query)
        await _show_stats_with_dynamics(query.message, db_user)
        return

    if action == "incidents":
        await _edit_markup(query)
        await _do_incidents(query.message, db_user)
        return

    if action == "duty":
        await _edit_markup(query)
        await _do_duty(query.message, db_user)
        return

    if action == "incident":
        if db_user.role.value not in ("admin", "member"):
            await query.answer("Нет доступа.", show_alert=True)
            return
        await _edit_markup(query)
        _reset(ctx)
        _set_state(ctx, S_INC_TITLE)
        ctx.user_data["inc_team"]     = db_user.team_id
        ctx.user_data["inc_reporter"] = db_user.id
        await _send(query.message,
                    "📝 <b>Регистрация инцидента</b>\n\nВведите название проблемы:")
        return

    if action == "dashboard":
        await query.answer()
        text = (
            "\U0001F310 <b>\u0414\u0430\u0448\u0431\u043e\u0440\u0434</b>\n\n"
            "\u041e\u0442\u043a\u0440\u043e\u0439\u0442\u0435 \u0432 \u0431\u0440\u0430\u0443\u0437\u0435\u0440\u0435:\n"
            "<code>http://localhost:8000/dashboard</code>"
        )
        await _send(query.message, text)
        return

    is_admin = db_user.role.value == "admin"

    if action == "surveys_menu":
        if not is_admin:
            await query.answer("Только для администраторов.", show_alert=True)
            return
        survey_menu_text = "📝 <b>Управление опросами</b>\n\nВыберите действие:"
        await _safe_edit_menu(query,
            survey_menu_text,
            _kb(
                [_btn("📋 Создать опрос",          "m:create_survey")],
                [_btn("🔄 Новый раунд опроса",     "m:new_round")],
                [_btn("📢 Разослать уведомление",  "m:dispatch_survey")],
                [_btn("🔔 Напомнить не ответившим","m:remind_survey")],
                [_btn("📈 Результаты опроса",      "m:survey_results")],
                [_btn("◀️ Назад в меню",           "m:back")],
            )
        )
        return

    if action == "remind_survey":
        if not is_admin:
            await query.answer("Только для администраторов.", show_alert=True)
            return
        await query.answer()
        from app.repositories.survey_repository import SurveyTemplateRepository
        from app.services.survey_service import SurveyService
        async with AsyncSessionFactory() as db:
            templates = await SurveyTemplateRepository(db).get_active_by_team(db_user.team_id)
        if not templates:
            await _send(query.message, "📭 Нет активных опросов.", _back())
            return
        template = templates[0]
        async with AsyncSessionFactory() as db:
            svc = SurveyService(db)
            session, _ = await svc.get_or_create_session(template.id)
            await db.commit()
        try:
            from app.bot.notifications import get_notifier
            n = get_notifier()
            sent = 0
            if n:
                sent = await n.remind_unanswered(db_user.team_id, template.title, session.id)
            await _send(
                query.message,
                f"🔔 <b>Напоминание отправлено!</b>\n\n"
                f"Опрос: «{template.title}»\n"
                f"Получили (не ответившие): {sent} участников",
                _back("m:surveys_menu"),
            )
        except Exception as e:
            logger.error("remind_survey error: %s", e)
            await _send(query.message, f"❌ Ошибка: {e}", _back("m:surveys_menu"))
        return

    if action == "survey_results":
        if not is_admin:
            await query.answer("Только для администраторов.", show_alert=True)
            return
        await query.answer()
        await _show_survey_results(query.message, db_user)
        return

    if action == "dispatch_survey":
        if not is_admin:
            await query.answer("Только для администраторов.", show_alert=True)
            return
        await _edit_markup(query)
        template = await _get_first_active_survey(db_user.team_id)
        if not template:
            await _send(query.message, "📭 Нет активных опросов.", _back())
            return
        try:
            from app.bot.notifications import get_notifier
            from app.repositories.survey_repository import SurveyTemplateRepository
            from app.services.survey_service import SurveyService

            async with AsyncSessionFactory() as db:
                svc = SurveyService(db)
                session, _ = await svc.get_or_create_session(template.id)
                await db.commit()

            n = get_notifier()
            sent = 0
            if n:
                sent = await n.dispatch_survey(db_user.team_id, template.title, session.id)

                try:
                    from app.bot.scheduler import _scheduler_instance
                    if _scheduler_instance:
                        _scheduler_instance.schedule_reminder(
                            session.id, db_user.team_id, template.title, delay_hours=4
                        )
                except Exception:
                    pass

            await _send(
                query.message,
                f"📢 <b>Уведомление разослано!</b>\n\n"
                f"Опрос: «{template.title}»\n"
                f"Получили: {sent} участников\n"
                f"🔔 Автонапоминание придёт через 4 часа",
                _back("m:surveys_menu"),
            )
        except Exception as e:
            logger.error("dispatch_survey error: %s", e)
            await _send(query.message, f"❌ Ошибка рассылки: {e}", _back())
        return

    if action == "new_round":
        if db_user.role.value != "admin":
            await query.answer("Только для администраторов.", show_alert=True)
            return
        await _edit_markup(query)
        template = await _get_first_active_survey(db_user.team_id)
        if not template:
            await _send(query.message, "📭 Нет активных опросов.", _back())
            return
        from app.services.survey_service import SurveyService
        try:
            async with AsyncSessionFactory() as db:
                svc     = SurveyService(db)
                session = await svc.admin_start_new_session(template.id)
                await db.commit()
            sent = 0
            try:
                from app.bot.notifications import get_notifier
                n = get_notifier()
                if n:
                    sent = await n.dispatch_survey(db_user.team_id, template.title, session.id)
            except Exception as e:
                logger.error("dispatch notification error: %s", e)

            await _send(
                query.message,
                f"🔄 <b>Новый раунд запущен!</b>\n\n"
                f"Опрос: «{template.title}»\n"
                f"Сессия #{session.id}\n\n"
                f"Уведомление отправлено: {sent} участникам.",
                _back(),
            )
        except Exception as e:
            logger.error("new_round error: %s", e)
            await _send(query.message, f"❌ Ошибка: {e}", _back())
        return

    if action == "create_survey":
        if db_user.role.value != "admin":
            await query.answer("Только для администраторов.", show_alert=True)
            return
        await _edit_markup(query)
        _reset(ctx)
        _set_state(ctx, S_CS_TITLE)
        ctx.user_data["cs_team"]      = db_user.team_id
        ctx.user_data["cs_questions"] = []
        await _send(query.message,
                    "📋 <b>Создание опроса</b>\n\nВведите название опроса:")
        return

    if action == "team":
        if db_user.role.value != "admin":
            await query.answer("Только для администраторов.", show_alert=True)
            return
        await _edit_markup(query)
        await _do_team_menu(query.message, db_user)
        return

async def _do_start_survey(message, ctx, db_user) -> None:
    from app.repositories.survey_repository import SurveyTemplateRepository
    from app.services.survey_service import SurveyService
    is_admin = db_user.role.value == "admin"

    async with AsyncSessionFactory() as db:
        templates = await SurveyTemplateRepository(db).get_active_by_team(db_user.team_id)

    if not templates:
        await _send(message, "📭 Нет активных опросов.", _back())
        return

    survey_statuses = []
    for t in templates:
        async with AsyncSessionFactory() as db:
            svc = SurveyService(db)
            session, _ = await svc.get_or_create_session(t.id)
            await db.commit()
        q_count = len(t.questions)
        if q_count > 0:
            async with AsyncSessionFactory() as db:
                svc = SurveyService(db)
                key = await svc.build_respondent_key(
                    db_user.telegram_id, session.id, t.is_anonymous
                )
                done = await svc.already_answered_session(session.id, key, q_count)
        else:
            done = False
        survey_statuses.append((t, session, done))

    if is_admin:

        if len(survey_statuses) == 1:
            t, session, done = survey_statuses[0]
            status = "✅ пройден вами" if done else "⏳ не пройден вами"
            buttons = [
                [_btn(f"📝 Пройти · {status}", f"pick_survey:{t.id}")],
                [_btn(f"🔄 Новый раунд", f"new_round_direct:{t.id}")],
                [_btn("◀️ Назад", "m:back")],
            ]
            await _send(message, f"📋 <b>{t.title}</b>\nСтатус: {status}", _kb(*buttons))
            return
        else:
            lines = ["📋 <b>Активные опросы:</b>\n"]
            buttons = []
            for t, session, done in survey_statuses:
                icon = "✅" if done else "📝"
                status = "пройден" if done else "не пройден"
                lines.append(f"{icon} {t.title} — {status}")
                row = [_btn(f"{icon} {t.title}", f"pick_survey:{t.id}")]
                if done:
                    row.append(_btn("🔄 Раунд", f"new_round_direct:{t.id}"))
                buttons.append(row)
            buttons.append([_btn("◀️ Назад", "m:back")])
            await _send(message, "\n".join(lines), _kb(*buttons))
            return
    else:

        pending = [(t, s) for t, s, done in survey_statuses if not done]
        if not pending:
            await _send(
                message,
                "✅ <b>Вы прошли все активные опросы!</b>\n\n"
                "Когда администратор запустит новый раунд — вы получите уведомление.",
                _back()
            )
            return
        if len(pending) == 1:
            template, session = pending[0]
        else:
            buttons = [
                [_btn(f"📝 {t.title}", f"pick_survey:{t.id}")]
                for t, s in pending
            ]
            buttons.append([_btn("◀️ Назад", "m:back")])
            await _send(message, "Выберите опрос:", _kb(*buttons))
            return

    try:
        async with AsyncSessionFactory() as db:
            svc = SurveyService(db)
            session, is_new = await svc.get_or_create_session(template.id)
            await db.commit()
    except Exception as e:
        logger.error("start_session error: %s", e)
        await _send(message, "❌ Ошибка запуска опроса. Попробуйте снова.")
        return

    questions = [
        {
            "id":     q.id,
            "text":   q.text,
            "type":   q.question_type.value if hasattr(q.question_type, "value") else q.question_type,
            "params": json.loads(q.type_params) if q.type_params else {},
        }
        for q in sorted(template.questions, key=lambda x: x.order)
    ]

    try:
        async with AsyncSessionFactory() as db:
            svc = SurveyService(db)
            key = await svc.build_respondent_key(
                db_user.telegram_id, session.id, template.is_anonymous
            )
            already_done = await svc.already_answered_session(
                session.id, key, len(questions)
            )
    except Exception as e:
        logger.error("already_answered check error: %s", e)
        already_done = False

    if already_done:
        await _send(
            message,
            f"✅ Вы уже прошли опрос «{template.title}».\n\n"
            "Ждём ответов от остальных участников.",
            _back()
        )
        return

    _set_state(ctx, S_SURVEY)
    ctx.user_data["s_session_id"] = session.id
    ctx.user_data["s_title"]      = template.title
    ctx.user_data["s_anonymous"]  = template.is_anonymous
    ctx.user_data["s_questions"]  = questions
    ctx.user_data["s_index"]      = 0

    total = len(questions)
    await _send(
        message,
        f"📝 <b>{template.title}</b>\n\n"
        f"Начинаем опрос ({total} вопросов).\n"
        f"Анонимность: {'✅' if template.is_anonymous else '❌'}\n\n"
        f"/cancel — отменить",
    )
    await _survey_send_question(message, ctx)

async def _survey_send_question(message, ctx) -> None:
    questions = ctx.user_data["s_questions"]
    idx       = ctx.user_data["s_index"]

    if idx >= len(questions):
        await _survey_done(message, ctx)
        return

    q      = questions[idx]
    params = q["params"] or {}
    text   = f"<b>Вопрос {idx+1}/{len(questions)}</b>\n\n{q['text']}"

    ctx.user_data["s_cur_id"]   = q["id"]
    ctx.user_data["s_cur_type"] = q["type"]

    if q["type"] == "scale":
        lo, hi = params.get("min", 1), params.get("max", 5)
        row    = [_btn(str(i), f"sq:scale:{i}") for i in range(lo, hi + 1)]
        await _send(message, text, _kb(row))

    elif q["type"] == "multiple_choice":
        options = params.get("options", [])
        rows    = [[_btn(o, f"sq:choice:{o}")] for o in options]
        await _send(message, text, _kb(*rows))

    else:
        await _send(message, text + "\n\n<i>Введите ответ текстом:</i>")

async def _survey_save_answer(update: Update, ctx, numeric=None,
                               choice=None, text_val=None) -> None:
    from app.services.survey_service import SurveyService
    from app.api.routers.schemas_survey import SubmitResponse

    tg_id      = update.effective_user.id
    session_id = ctx.user_data["s_session_id"]
    is_anon    = ctx.user_data.get("s_anonymous", True)
    q_id       = ctx.user_data["s_cur_id"]

    data = SubmitResponse(
        question_id=q_id,
        numeric_value=numeric,
        choice_value=choice,
        text_value=text_val,
    )
    try:
        async with AsyncSessionFactory() as db:
            svc = SurveyService(db)
            key = await svc.build_respondent_key(tg_id, session_id, is_anon)
            await svc.submit_response(session_id, key, data)
            await db.commit()
        logger.info("Answer saved session=%d q=%d", session_id, q_id)
    except ValueError as e:
        logger.warning("Duplicate answer skipped: %s", e)
    except Exception as e:
        logger.error("save_answer error: %s", e)

async def _survey_next(message, ctx) -> None:
    ctx.user_data["s_index"] += 1
    await _survey_send_question(message, ctx)

async def _survey_done(message, ctx) -> None:
    from app.core.events import event_bus, Events
    from app.services.survey_service import SurveyService

    session_id = ctx.user_data.get("s_session_id")
    title      = ctx.user_data.get("s_title", "опрос")
    _reset(ctx)

    await _send(
        message,
        f"✅ <b>Спасибо!</b> Опрос «{title}» завершён.\n"
        f"Ваши ответы сохранены.",
        _back(),
    )

    if session_id:
        try:

            async with AsyncSessionFactory() as db:
                svc = SurveyService(db)
                await svc.complete_session(session_id)
                await db.commit()
        except Exception as e:
            logger.error("complete_session error: %s", e)
        try:
            await event_bus.publish(Events.SURVEY_COMPLETED, session_id=session_id)
        except Exception as e:
            logger.error("event publish error: %s", e)

async def cb_survey_answer(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    if _state(ctx) != S_SURVEY:
        await query.answer("Нет активного опроса. Напишите /start", show_alert=True)
        return

    parts = query.data.split(":", 2)
    if len(parts) < 3:
        return

    _, q_type, value = parts
    await _edit_markup(query)

    if q_type == "scale":
        await _survey_save_answer(update, ctx, numeric=float(value))
    else:
        await _survey_save_answer(update, ctx, choice=value)

    await _survey_next(query.message, ctx)

async def cb_inc_cat(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    if _state(ctx) != S_INC_CAT:
        return
    ctx.user_data["inc_cat"] = query.data.split(":", 1)[1]
    _set_state(ctx, S_INC_PRI)
    await _edit_markup(query)
    await _send(query.message, "Выберите приоритет:", _kb(
        [_btn("🟢 Низкий",      "ip:low")],
        [_btn("🟡 Средний",     "ip:medium")],
        [_btn("🔴 Высокий",     "ip:high")],
        [_btn("🚨 Критический", "ip:critical")],
    ))

async def cb_inc_pri(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    if _state(ctx) != S_INC_PRI:
        return
    priority = query.data.split(":", 1)[1]
    await _edit_markup(query)

    from app.api.routers.schemas_other import IncidentCreate, IncidentPriority
    from app.services.incident_service import IncidentService
    from app.core.events import event_bus, Events

    data = IncidentCreate(
        title=ctx.user_data["inc_title"],
        category=ctx.user_data["inc_cat"],
        priority=IncidentPriority(priority),
    )
    try:
        async with AsyncSessionFactory() as db:
            svc      = IncidentService(db)
            incident = await svc.create(
                team_id=ctx.user_data["inc_team"],
                data=data,
                reporter_id=ctx.user_data.get("inc_reporter"),
            )
            await db.commit()
        await event_bus.publish(
            Events.INCIDENT_CREATED,
            incident_id=incident.id,
            team_id=incident.team_id,
        )
        deadline = (
            incident.sla_deadline.strftime("%d.%m %H:%M")
            if incident.sla_deadline else "—"
        )
        _reset(ctx)
        await _send(
            query.message,
            f"✅ Инцидент <b>#{incident.id}</b> зарегистрирован!\n"
            f"Категория: {incident.category}\n"
            f"Приоритет: {incident.priority.value}\n"
            f"SLA-срок: {deadline}",
            _back(),
        )
    except Exception as e:
        logger.error("create incident error: %s", e)
        _reset(ctx)
        await _send(query.message, "❌ Ошибка при создании инцидента.", _back())

async def cb_create_survey(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    query  = update.callback_query
    await query.answer()
    parts  = query.data.split(":")
    action = parts[1]
    value  = parts[2] if len(parts) > 2 else ""
    state  = _state(ctx)

    if action == "anon":
        await _edit_markup(query)
        ctx.user_data["cs_anonymous"] = (value == "yes")
        _set_state(ctx, S_CS_Q_TEXT)
        mode = "✅ анонимный" if value == "yes" else "👤 именной"
        n    = len(ctx.user_data.get("cs_questions", [])) + 1
        await _send(query.message,
                    f"Режим: <b>{mode}</b>\n\nВведите текст вопроса {n}:")

    elif action == "qtype":
        await _edit_markup(query)
        if value == "choice":
            _set_state(ctx, S_CS_Q_OPTS)
            await _send(query.message,
                        "Введите варианты ответа — каждый с новой строки:\n\n"
                        "Например:\nОтлично\nХорошо\nПлохо")
        elif value == "scale":
            _cs_add_question(ctx, "scale")
            await _cs_ask_more(query.message, ctx)
        elif value == "text":
            _cs_add_question(ctx, "open_text")
            await _cs_ask_more(query.message, ctx)

    elif action == "more":
        await _edit_markup(query)
        if value == "yes":
            if len(ctx.user_data.get("cs_questions", [])) >= 10:
                await _send(query.message,
                            "⚠️ Максимум 10 вопросов. Завершите опрос.",
                            _kb([_btn("✅ Завершить", "cs:sched")]))
                return
            _set_state(ctx, S_CS_Q_TEXT)
            n = len(ctx.user_data["cs_questions"]) + 1
            await _send(query.message, f"Введите текст вопроса {n}:")
        else:
            await _send(query.message, "Выберите расписание рассылки:", _kb(
                [_btn("📅 Вручную (/survey)",   "cs:sched:manual")],
                [_btn("📆 Ежедневно в 10:00",   "cs:sched:daily")],
                [_btn("🗓 По пятницам в 16:00", "cs:sched:weekly")],
            ))

    elif action == "sched":
        await _edit_markup(query)
        qs = ctx.user_data.get("cs_questions", [])
        if not qs:
            await _send(query.message, "❌ Добавьте хотя бы один вопрос.")
            return
        await _cs_save_survey(query.message, ctx, value)

def _cs_add_question(ctx, q_type: str, options: list | None = None) -> None:
    ctx.user_data["cs_questions"].append({
        "text":    ctx.user_data.pop("cs_cur_text", ""),
        "type":    q_type,
        "options": options or [],
    })

async def _cs_ask_more(message, ctx) -> None:
    qs    = ctx.user_data["cs_questions"]
    lines = "\n".join(
        f"  {i+1}. {q['text']}" for i, q in enumerate(qs)
    )
    await _send(
        message,
        f"✅ Вопрос добавлен!\n\n<b>Вопросов: {len(qs)}</b>\n{lines}\n\nЧто дальше?",
        _kb(
            [_btn("➕ Добавить вопрос",  "cs:more:yes")],
            [_btn("✅ Завершить опрос",  "cs:more:no")],
        ),
    )

async def _cs_save_survey(message, ctx, schedule: str) -> None:
    from app.services.survey_service import SurveyService
    from app.api.routers.schemas_survey import (
        SurveyTemplateCreate, QuestionCreate, ScheduleConfig,
    )
    from app.models.models import QuestionType, ScheduleMode

    qtype_map = {
        "scale":           QuestionType.SCALE,
        "multiple_choice": QuestionType.MULTIPLE_CHOICE,
        "open_text":       QuestionType.OPEN_TEXT,
    }
    sched_map = {
        "manual": ScheduleConfig(mode=ScheduleMode.MANUAL, time="09:00"),
        "daily":  ScheduleConfig(mode=ScheduleMode.DAILY,  time="10:00"),
        "weekly": ScheduleConfig(mode=ScheduleMode.WEEKLY, time="16:00", day_of_week=4),
    }

    qs = []
    for i, q in enumerate(ctx.user_data["cs_questions"]):
        params = None
        if q["type"] == "scale":
            params = {"min": 1, "max": 5}
        elif q["type"] == "multiple_choice":
            params = {"options": q["options"]}
        qs.append(QuestionCreate(
            order=i + 1,
            text=q["text"],
            question_type=qtype_map[q["type"]],
            type_params=params,
        ))

    data = SurveyTemplateCreate(
        title=ctx.user_data["cs_title"],
        is_anonymous=ctx.user_data.get("cs_anonymous", True),
        questions=qs,
        schedule=sched_map.get(schedule, sched_map["manual"]),
    )
    team_id = ctx.user_data["cs_team"]
    title   = ctx.user_data["cs_title"]
    anon    = ctx.user_data.get("cs_anonymous", True)
    _reset(ctx)

    try:
        async with AsyncSessionFactory() as db:
            template = await SurveyService(db).create_survey(team_id, data)
            await db.commit()
        sched_label = {
            "manual": "вручную",
            "daily":  "ежедневно в 10:00",
            "weekly": "по пятницам в 16:00",
        }.get(schedule, "вручную")
        await _send(
            message,
            f"🎉 <b>Опрос создан!</b>\n\n"
            f"Название: <b>{title}</b>\n"
            f"Вопросов: {len(template.questions)}\n"
            f"Режим: {'✅ анонимный' if anon else '👤 именной'}\n"
            f"Расписание: {sched_label}\n\n"
            f"Участники проходят опрос через /survey или кнопку «📝 Пройти опрос»",
            _back(),
        )
    except Exception as e:
        logger.error("create survey error: %s", e)
        await _send(message, "❌ Ошибка создания опроса. Попробуйте снова.", _back())

async def _do_team_menu(message, db_user) -> None:
    from app.models.models import Team
    async with AsyncSessionFactory() as s:
        team = await s.get(Team, db_user.team_id)
    code = team.invite_code or "не задан"
    await _send(
        message,
        f"👥 <b>Управление командой</b>\n\n"
        f"Команда: <b>{team.name}</b>\n"
        f"Инвайт-код: <code>{code}</code>\n\n"
        f"Участники входят: /start → «Войти по коду»",
        _kb(
            [_btn("👤 Участники",        "team:members")],
            [_btn("🔄 Новый код",        "team:newcode"),
             _btn("✏️ Переименовать",    "team:rename")],
            [_btn("◀️ Назад в меню",     "m:back")],
        ),
    )

async def cb_team(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    query   = update.callback_query
    await query.answer()
    action  = query.data.split(":")[1]
    db_user = await _get_user(update.effective_user.id)

    if not db_user or db_user.role.value != "admin":
        await query.answer("Только для администраторов.", show_alert=True)
        return

    await _edit_markup(query)

    if action == "members":
        await _team_show_members(query.message, db_user)

    elif action == "newcode":
        from app.services.team_service import TeamService
        async with AsyncSessionFactory() as s:
            code = await TeamService(s).regenerate_invite_code(db_user.team_id)
            await s.commit()
        await _send(query.message,
                    f"✅ Новый инвайт-код: <code>{code}</code>\n"
                    f"Старый код больше не работает.",
                    _back("m:team"))

    elif action == "rename":
        _set_state(ctx, S_TEAM_RENAME)
        await _send(query.message, "✏️ Введите новое название команды:")

    elif action.startswith("remove_"):
        uid = int(action.split("_")[1])
        from app.services.team_service import TeamService
        async with AsyncSessionFactory() as s:
            ok = await TeamService(s).remove_member(db_user.team_id, uid)
            await s.commit()
        await _send(query.message,
                    "✅ Участник удалён." if ok else "❌ Нельзя удалить администратора.",
                    _back("m:team"))

    elif action.startswith("promote_"):
        uid = int(action.split("_")[1])
        from app.services.team_service import TeamService
        async with AsyncSessionFactory() as s:
            await TeamService(s).promote_to_admin(db_user.team_id, uid)
            await s.commit()
        await _send(query.message, "✅ Участник назначен администратором.", _back("m:team"))

async def _team_show_members(message, db_user) -> None:
    from app.services.team_service import TeamService
    async with AsyncSessionFactory() as s:
        members = await TeamService(s).get_members(db_user.team_id)
    if not members:
        await _send(message, "Нет участников.", _back("m:team"))
        return
    lines   = [f"👥 <b>Участники ({len(members)})</b>\n"]
    buttons = []
    for m in members:
        icon = "👑" if m.role.value == "admin" else "👤"
        name = m.full_name or m.username or f"id:{m.id}"
        lines.append(f"{icon} {name}")
        if m.role.value != "admin":
            buttons.append([
                _btn(f"❌ Удалить {name}", f"team:remove_{m.id}"),
            ])
            buttons.append([
                _btn(f"👑 → Админ {name}", f"team:promote_{m.id}"),
            ])
    buttons.append([_btn("◀️ Назад", "m:team")])
    await _send(message, "\n".join(lines), InlineKeyboardMarkup(buttons))

async def _do_stats(message, db_user) -> None:
    from sqlalchemy import select, func
    from app.models import SurveySession, SurveyTemplate, AnalysisResult, SessionStatus
    async with AsyncSessionFactory() as db:
        r1 = await db.execute(
            select(func.count(SurveySession.id)).join(SurveyTemplate)
            .where(SurveyTemplate.team_id == db_user.team_id,
                   SurveySession.status == SessionStatus.COMPLETED)
        )
        completed = r1.scalar() or 0
        r2 = await db.execute(
            select(AnalysisResult).join(SurveySession).join(SurveyTemplate)
            .where(SurveyTemplate.team_id == db_user.team_id)
            .order_by(AnalysisResult.analyzed_at.desc()).limit(1)
        )
        last = r2.scalar_one_or_none()

    lines = ["📊 <b>Статистика команды</b>\n", f"Завершено опросов: <b>{completed}</b>"]
    if last:
        lines += [
            "\n<b>Последний анализ:</b>",
            f"  Средняя оценка: <b>{last.avg_score:.2f}</b>",
            f"  😊 {last.positive_ratio:.0%}  "
            f"😐 {last.neutral_ratio:.0%}  "
            f"😞 {last.negative_ratio:.0%}",
            f"  Аномалия: {'⚠️ да' if last.has_anomaly else '✅ нет'}",
        ]
    else:
        lines.append("\nДанных пока нет — пройдите первый опрос!")
    await _send(message, "\n".join(lines), _back())

async def _do_incidents(message, db_user, page: int = 0) -> None:
    from app.services.incident_service import IncidentService
    PAGE_SIZE = 5
    async with AsyncSessionFactory() as db:
        all_inc = await IncidentService(db).get_by_team(db_user.team_id)
    open_inc = [i for i in all_inc if i.status.value not in ("resolved", "closed")]
    if not open_inc:
        await _send(message, "✅ Открытых инцидентов нет!", _back())
        return
    total   = len(open_inc)
    start   = page * PAGE_SIZE
    end     = min(start + PAGE_SIZE, total)
    page_items = open_inc[start:end]

    emoji  = {"low":"🟢","medium":"🟡","high":"🔴","critical":"🚨"}
    lines  = [f"🔴 <b>Открытые инциденты ({total})</b> · стр. {page+1}\n"]
    for i in page_items:
        lines.append(f"{emoji.get(i.priority.value,'📌')} <b>#{i.id}</b> {i.title}")
        lines.append(f"   {i.status.value} | {i.category}")

    nav = []
    if page > 0:
        nav.append(_btn(f"◀ Пред.", f"inc_page:{page-1}:{db_user.team_id}"))
    if end < total:
        nav.append(_btn(f"След. ▶", f"inc_page:{page+1}:{db_user.team_id}"))
    rows = [nav] if nav else []
    rows.append([_btn("◀️ Назад в меню", "m:back")])
    await _send(message, "\n".join(lines), _kb(*rows))

async def _do_duty(message, db_user) -> None:
    from app.services.rotation_service import RotationService
    async with AsyncSessionFactory() as db:
        svc    = RotationService(db)
        duties = await svc.get_duties_by_team(db_user.team_id)
    if not duties:
        await _send(message, "📭 Дежурств не настроено.", _back())
        return
    lines = ["🔄 <b>Текущие дежурные:</b>\n"]
    async with AsyncSessionFactory() as db:
        svc = RotationService(db)
        for d in duties:
            a    = await svc.get_current_assignee(d.id)
            name = (a.full_name or a.username or f"id:{a.id}") if a else "не назначен"
            lines.append(f"• <b>{d.name}</b>: {name}")
    await _send(message, "\n".join(lines), _back())

async def text_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    state   = _state(ctx)
    text    = update.message.text.strip()
    tg_user = update.effective_user

    if state == S_TEAM_CREATE:
        if len(text) < 2:
            await _send(update.message, "⚠️ Слишком короткое название. Введите ещё раз:")
            return
        from app.services.team_service import TeamService
        async with AsyncSessionFactory() as db:
            team, _ = await TeamService(db).create_team(
                name=text,
                admin_telegram_id=tg_user.id,
                admin_name=tg_user.full_name or tg_user.first_name,
            )
            await db.commit()
        _reset(ctx)
        await _send(update.message,
                    f"🎉 <b>Команда «{team.name}» создана!</b>\n\n"
                    f"Вы — администратор.\n\n"
                    f"📨 Инвайт-код для участников:\n<code>{team.invite_code}</code>\n\n"
                    f"Участники: /start → «Войти по коду»")
        db_user = await _get_user(tg_user.id)
        if db_user:
            await _show_menu(update, db_user)
        return

    if state == S_TEAM_JOIN:
        from app.services.team_service import TeamService
        async with AsyncSessionFactory() as db:
            result = await TeamService(db).join_by_code(
                code=text,
                telegram_id=tg_user.id,
                full_name=tg_user.full_name or tg_user.first_name,
                username=tg_user.username,
            )
            await db.commit()
        if not result:
            await _send(update.message,
                        "❌ Код не найден. Проверьте правильность и попробуйте снова.")
            return
        user, team = result
        _reset(ctx)
        await _send(update.message, f"✅ <b>Вы вошли в команду «{team.name}»!</b>")
        db_user = await _get_user(tg_user.id)
        if db_user:
            await _show_menu(update, db_user)
        return

    if state == S_TEAM_RENAME:
        db_user = await _get_user(tg_user.id)
        from app.services.team_service import TeamService
        async with AsyncSessionFactory() as db:
            team = await TeamService(db).rename_team(db_user.team_id, text)
            await db.commit()
        _reset(ctx)
        await _send(update.message, f"✅ Команда переименована в «{team.name}».", _back())
        return

    if state == S_CS_TITLE:
        if len(text) < 2:
            await _send(update.message, "⚠️ Слишком короткое название. Введите ещё раз:")
            return
        ctx.user_data["cs_title"] = text
        await _send(update.message,
                    f"Опрос: <b>{text}</b>\n\nВыберите режим:",
                    _kb(
                        [_btn("✅ Анонимный", "cs:anon:yes")],
                        [_btn("👤 Именной",   "cs:anon:no")],
                    ))
        return

    if state == S_CS_Q_TEXT:
        if len(text) < 3:
            await _send(update.message, "⚠️ Слишком короткий вопрос. Введите ещё раз:")
            return
        ctx.user_data["cs_cur_text"] = text
        await _send(update.message,
                    f"Вопрос: <b>{text}</b>\n\nВыберите тип:",
                    _kb(
                        [_btn("⭐ Шкала 1–5",          "cs:qtype:scale")],
                        [_btn("📌 Выбор из вариантов",  "cs:qtype:choice")],
                        [_btn("✍️ Свободный ответ",     "cs:qtype:text")],
                    ))
        return

    if state == S_CS_Q_OPTS:
        opts = [o.strip() for o in text.split("\n") if o.strip()]
        if len(opts) < 2:
            await _send(update.message,
                        "⚠️ Нужно минимум 2 варианта. Каждый с новой строки:")
            return
        ctx.user_data["cs_cur_opts"] = opts
        _cs_add_question(ctx, "multiple_choice", opts)
        await _cs_ask_more(update.message, ctx)
        return

    if state == S_INC_TITLE:
        ctx.user_data["inc_title"] = text
        _set_state(ctx, S_INC_CAT)
        await _send(update.message, "Выберите категорию:", _kb(
            [_btn("⚙️ Процессы",       "ic:процессы")],
            [_btn("💬 Коммуникация",    "ic:коммуникация")],
            [_btn("🖥 Инфраструктура",  "ic:инфраструктура")],
            [_btn("📄 Документация",    "ic:документация")],
        ))
        return

    if state == S_SURVEY:
        if ctx.user_data.get("s_cur_type") != "open_text":
            await _send(update.message, "⚠️ Нажмите одну из кнопок выше.")
            return
        await _survey_save_answer(update, ctx, text_val=text)
        await _survey_next(update.message, ctx)
        return

    db_user = await _get_user(tg_user.id)
    if db_user and db_user.is_active:
        await _show_menu(update, db_user)
    else:
        await _show_welcome(update)

async def cmd_survey(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    db_user = await _get_user(update.effective_user.id)
    if not db_user:
        await _send(update.message, "❌ Используйте /start.")
        return
    if _state(ctx) and _state(ctx).startswith("cs_"):
        await _send(update.message, "⚠️ Вы создаёте опрос. Отмените его командой /cancel.")
        return
    _reset(ctx)
    await _do_start_survey(update.message, ctx, db_user)

async def cmd_create_survey(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    db_user = await _get_user(update.effective_user.id)
    if not db_user or db_user.role.value != "admin":
        await _send(update.message, "❌ Только для администраторов.")
        return
    _reset(ctx)
    _set_state(ctx, S_CS_TITLE)
    ctx.user_data["cs_team"]      = db_user.team_id
    ctx.user_data["cs_questions"] = []
    await _send(update.message, "📋 <b>Создание опроса</b>\n\nВведите название опроса:")

async def cmd_incident(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    db_user = await _get_user(update.effective_user.id)
    if not db_user:
        await _send(update.message, "❌ Используйте /start.")
        return
    _reset(ctx)
    _set_state(ctx, S_INC_TITLE)
    ctx.user_data["inc_team"]     = db_user.team_id
    ctx.user_data["inc_reporter"] = db_user.id
    await _send(update.message,
                "📝 <b>Регистрация инцидента</b>\n\nВведите название проблемы:")

async def cmd_incidents(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    db_user = await _get_user(update.effective_user.id)
    if not db_user:
        await _send(update.message, "❌ Используйте /start.")
        return
    await _do_incidents(update.message, db_user)

async def cmd_stats(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    db_user = await _get_user(update.effective_user.id)
    if not db_user:
        await _send(update.message, "❌ Используйте /start.")
        return
    await _do_stats(update.message, db_user)

async def cmd_team(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    db_user = await _get_user(update.effective_user.id)
    if not db_user or db_user.role.value != "admin":
        await _send(update.message, "❌ Только для администраторов.")
        return
    await _do_team_menu(update.message, db_user)

async def error_handler(update: object, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    logger.error("Unhandled exception: %s", ctx.error, exc_info=ctx.error)

async def cb_incidents_page(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await q.answer()
    await _edit_markup(q)
    _, page_str, team_id_str = q.data.split(":")
    page    = int(page_str)
    db_user = await _get_user(update.effective_user.id)
    if db_user:
        await _do_incidents(q.message, db_user, page=page)

async def cb_pick_survey(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await q.answer()
    await _edit_markup(q)

    template_id = int(q.data.split(":")[1])
    db_user = await _get_user(update.effective_user.id)
    if not db_user:
        return

    from app.repositories.survey_repository import SurveyTemplateRepository
    from app.services.survey_service import SurveyService
    async with AsyncSessionFactory() as db:
        template = await SurveyTemplateRepository(db).get_by_id_with_questions(template_id)

    if not template:
        await _send(q.message, "❌ Опрос не найден.", _back())
        return

    try:
        async with AsyncSessionFactory() as db:
            svc = SurveyService(db)
            session, _ = await svc.get_or_create_session(template.id)
            await db.commit()
    except Exception as e:
        logger.error("pick_survey start_session error: %s", e)
        await _send(q.message, "❌ Ошибка запуска опроса.")
        return

    questions = [
        {
            "id":     qu.id,
            "text":   qu.text,
            "type":   qu.question_type.value if hasattr(qu.question_type, "value") else qu.question_type,
            "params": json.loads(qu.type_params) if qu.type_params else {},
        }
        for qu in sorted(template.questions, key=lambda x: x.order)
    ]

    try:
        async with AsyncSessionFactory() as db:
            svc = SurveyService(db)
            key = await svc.build_respondent_key(
                db_user.telegram_id, session.id, template.is_anonymous
            )
            already_done = await svc.already_answered_session(
                session.id, key, len(questions)
            )
    except Exception:
        already_done = False

    if already_done:
        await _send(q.message,
            f"✅ Вы уже прошли опрос «{template.title}».\n\nЖдём остальных.",
            _back())
        return

    _set_state(ctx, S_SURVEY)
    ctx.user_data["s_session_id"] = session.id
    ctx.user_data["s_title"]      = template.title
    ctx.user_data["s_anonymous"]  = template.is_anonymous
    ctx.user_data["s_questions"]  = questions
    ctx.user_data["s_index"]      = 0

    await _send(
        q.message,
        f"📝 <b>{template.title}</b>\n\n"
        f"Вопросов: {len(questions)} · "
        f"{'Анонимно ✅' if template.is_anonymous else 'Именно 👤'}\n\n"
        f"/cancel — отменить",
    )
    await _survey_send_question(q.message, ctx)

async def cb_new_round_direct(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await q.answer()
    await _edit_markup(q)

    template_id = int(q.data.split(":")[1])
    db_user = await _get_user(update.effective_user.id)
    if not db_user or db_user.role.value != "admin":
        await q.answer("Только для администраторов.", show_alert=True)
        return

    from app.repositories.survey_repository import SurveyTemplateRepository
    from app.services.survey_service import SurveyService
    async with AsyncSessionFactory() as db:
        template = await SurveyTemplateRepository(db).get_by_id_with_questions(template_id)

    if not template:
        await _send(q.message, "❌ Опрос не найден.", _back())
        return

    try:
        async with AsyncSessionFactory() as db:
            svc = SurveyService(db)
            session = await svc.admin_start_new_session(template_id)
            await db.commit()

        sent = 0
        try:
            from app.bot.notifications import get_notifier
            n = get_notifier()
            if n:
                sent = await n.dispatch_survey(db_user.team_id, template.title, session.id)
        except Exception as e:
            logger.error("dispatch notification error: %s", e)

        await _send(
            q.message,
            f"🔄 <b>Новый раунд опроса запущен!</b>\n\n"
            f"Опрос: «{template.title}»\n"
            f"Сессия #{session.id}\n\n"
            f"Уведомление отправлено: {sent} участникам.",
            _back(),
        )
    except Exception as e:
        logger.error("new_round_direct error: %s", e)
        await _send(q.message, f"❌ Ошибка: {e}", _back())

async def _show_survey_results(message, db_user) -> None:
    from sqlalchemy import select
    from app.models import AnalysisResult, SurveySession, SurveyTemplate, SessionStatus

    async with AsyncSessionFactory() as db:

        result = await db.execute(
            select(AnalysisResult, SurveySession, SurveyTemplate)
            .join(SurveySession, AnalysisResult.session_id == SurveySession.id)
            .join(SurveyTemplate, SurveySession.template_id == SurveyTemplate.id)
            .where(SurveyTemplate.team_id == db_user.team_id)
            .order_by(AnalysisResult.analyzed_at.desc())
            .limit(1)
        )
        row = result.first()

    if not row:
        await _send(
            message,
            "📊 Нет данных анализа.\n\nПройдите опрос и дождитесь обработки результатов.",
            _back("m:surveys_menu"),
        )
        return

    ar, sess, tmpl = row

    import json
    kw_text = ""
    if ar.keywords_json:
        try:
            kws = json.loads(ar.keywords_json)[:5]
            kw_text = ", ".join(k["word"] for k in kws)
        except Exception:
            pass

    topics_text = ""
    if ar.topics_json:
        try:
            topics = json.loads(ar.topics_json)[:2]
            topics_text = "; ".join(t.get("label", "—") for t in topics)
        except Exception:
            pass

    anomaly_line = "⚠️ Обнаружена аномалия!" if ar.has_anomaly else "✅ Аномалий нет"

    lines = [
        f"📊 <b>Результаты: «{tmpl.title}»</b>",
        f"Дата: {ar.analyzed_at.strftime('%d.%m.%Y %H:%M')}",
        "",
        f"⭐ Средняя оценка: <b>{ar.avg_score:.2f} / 5.0</b>",
        f"😊 Позитив:    {ar.positive_ratio:.0%}",
        f"😐 Нейтрально: {ar.neutral_ratio:.0%}",
        f"😞 Негатив:    {ar.negative_ratio:.0%}",
        "",
        anomaly_line,
    ]
    if kw_text:
        lines.append(f"\n🔑 Ключевые слова: {kw_text}")
    if topics_text:
        lines.append(f"📌 Темы: {topics_text}")

    await _send(message, "\n".join(lines), _back("m:surveys_menu"))

async def _show_stats_with_dynamics(message, db_user) -> None:
    from sqlalchemy import select
    from app.models import AnalysisResult, SurveySession, SurveyTemplate, SessionStatus

    async with AsyncSessionFactory() as db:
        r1 = await db.execute(
            select(SurveySession)
            .join(SurveyTemplate)
            .where(
                SurveyTemplate.team_id == db_user.team_id,
                SurveySession.status == SessionStatus.COMPLETED,
            )
        )
        completed_count = len(r1.scalars().all())

        r2 = await db.execute(
            select(AnalysisResult)
            .join(SurveySession)
            .join(SurveyTemplate)
            .where(SurveyTemplate.team_id == db_user.team_id)
            .order_by(AnalysisResult.analyzed_at.desc())
            .limit(3)
        )
        analyses = list(reversed(r2.scalars().all()))

    lines = ["📊 <b>Статистика команды</b>\n", f"Завершено опросов: <b>{completed_count}</b>"]

    if not analyses:
        lines.append("\nДанных пока нет.")
        await _send(message, "\n".join(lines), _back())
        return

    last = analyses[-1]
    lines += [
        "",
        "<b>Последний опрос:</b>",
        f"  Оценка: <b>{last.avg_score:.2f}</b>",
        f"  😊 {last.positive_ratio:.0%}  😐 {last.neutral_ratio:.0%}  😞 {last.negative_ratio:.0%}",
        f"  {'⚠️ Аномалия' if last.has_anomaly else '✅ Норма'}",
    ]

    if len(analyses) >= 2:

        prev = analyses[-2]
        delta = last.avg_score - prev.avg_score
        if delta > 0.1:
            trend = f"📈 +{delta:.2f} (растёт)"
        elif delta < -0.1:
            trend = f"📉 {delta:.2f} (падает)"
        else:
            trend = "➡️ стабильно"
        lines.append(f"\n<b>Динамика:</b> {trend}")

    if len(analyses) >= 2:
        lines.append("\n<b>История оценок:</b>")
        for i, a in enumerate(analyses):
            date = a.analyzed_at.strftime("%d.%m")
            bar_len = int((a.avg_score / 5.0) * 10)
            bar = "█" * bar_len + "░" * (10 - bar_len)
            lines.append(f"  {date}: {bar} {a.avg_score:.1f}")

    await _send(message, "\n".join(lines), _back())

def build_application(token: str) -> Application:
    app = Application.builder().token(token).build()

    app.add_handler(CallbackQueryHandler(cb_onboard,        pattern=r"^onboard:"))
    app.add_handler(CallbackQueryHandler(cb_menu,           pattern=r"^m:"))
    app.add_handler(CallbackQueryHandler(cb_team,           pattern=r"^team:"))
    app.add_handler(CallbackQueryHandler(cb_survey_answer,  pattern=r"^sq:"))
    app.add_handler(CallbackQueryHandler(cb_inc_cat,        pattern=r"^ic:"))
    app.add_handler(CallbackQueryHandler(cb_inc_pri,        pattern=r"^ip:"))
    app.add_handler(CallbackQueryHandler(cb_pick_survey,       pattern=r"^pick_survey:"))
    app.add_handler(CallbackQueryHandler(cb_new_round_direct,  pattern=r"^new_round_direct:"))
    app.add_handler(CallbackQueryHandler(cb_incidents_page, pattern=r"^inc_page:"))
    app.add_handler(CallbackQueryHandler(cb_create_survey,  pattern=r"^cs:"))

    app.add_handler(CommandHandler("start",          cmd_start))
    app.add_handler(CommandHandler("help",           cmd_help))
    app.add_handler(CommandHandler("cancel",         cmd_cancel))
    app.add_handler(CommandHandler("survey",         cmd_survey))
    app.add_handler(CommandHandler("create_survey",  cmd_create_survey))
    app.add_handler(CommandHandler("incident",       cmd_incident))
    app.add_handler(CommandHandler("incidents",      cmd_incidents))
    app.add_handler(CommandHandler("stats",          cmd_stats))
    app.add_handler(CommandHandler("team",           cmd_team))

    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))

    app.add_error_handler(error_handler)

    return app
