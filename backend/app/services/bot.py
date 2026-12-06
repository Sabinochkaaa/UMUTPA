"""Бот: обработка webhook-обновлений Telegram (раздел 6 ТЗ).

- Идемпотентность: update_id пишется в processed_updates до обработки; повтор от Telegram
  отбрасывается. Обработка идёт после ответа 200 (фоновая задача), поэтому долгий вызов
  агента не вызывает повторной доставки.
- Пишут боту только привязанные родственники; всё остальное — приглашение ввести код.
- Тексты пользователей и голос не логируются.
- Всё основное доступно прямо в чате: меню внизу (Сегодня, Календарь, Задачи, Отчёт),
  календарь с отметкой «сделано» и добавлением напоминания на выбранный день, голосовые.
  Mini App остаётся для подробного редактирования.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any
from urllib.parse import quote

from app import schemas as s
from app.agents import intake as ia
from app.agents import reporter
from app.agents import schedule as sched
from app.bot import menu as bm
from app.bot import texts as bt
from app.core.config import Settings
from app.core.errors import AppError, ConflictError, NotFoundError
from app.core.logging import get_logger
from app.core.ratelimit import RULES, SlidingWindowLimiter
from app.db import models as m
from app.db.session import Database, scope_system
from app.repositories import Repo
from app.services import cards, drafts, events, family, mapping, reports, tasks
from app.services.context import Ctx, FamilyCtx
from app.services.media import Media
from app.services.notify import miniapp_link
from app.services.telegram import MAX_TEXT, Btn, Telegram, TelegramError, keyboard
from app.services.tokens import normalize_family_code

log = get_logger("bot")

ALLOWED_UPDATES = ["message", "callback_query", "my_chat_member"]
PENDING_DAY_TTL = timedelta(minutes=30)
MAX_VIDEO_SECONDS = 16  # кружок «до 15 секунд» с запасом на округление


def _lang(rel: m.Relative | None, user: dict[str, Any] | None = None) -> str:
    if rel is not None:
        return rel.language
    return "kk" if (user or {}).get("language_code") == "kk" else "ru"


class Bot:
    def __init__(self, settings: Settings, db: Database, media: Media, telegram: Telegram,
                 limiter: SlidingWindowLimiter, clock: Callable[[], datetime]) -> None:
        self.settings = settings
        self.db = db
        self.media = media
        self.tg = telegram
        self.limiter = limiter
        self.clock = clock
        # Дата, выбранная в календаре кнопкой «➕ Напоминание»: следующее сообщение — на этот день.
        # В памяти процесса (одна реплика); после перезапуска родственник просто выберет день снова.
        self._pending_day: dict[int, tuple[date, datetime]] = {}
        # Создание семьи прямо в чате: tg_id → (имя близкого или None, когда начали).
        self._onboarding: dict[int, tuple[str | None, datetime]] = {}
        # Кружок без подписи ждёт ответа «Чья это карточка?»: tg_id → (file_id, когда прислали).
        self._pending_video: dict[int, tuple[str, datetime]] = {}

    # ---------------------------------------------------------------- настройка при старте

    async def setup(self) -> None:
        """setWebhook с secret_token и allowed_updates, команды и кнопка меню Mini App. Идемпотентно."""
        base = str(self.settings.public_base_url).rstrip("/")
        secret = self.settings.telegram_webhook_secret
        payload: dict[str, Any] = {"url": f"{base}/tg/webhook", "allowed_updates": ALLOWED_UPDATES,
                                   "max_connections": 20}
        if secret is not None:
            payload["secret_token"] = secret.get_secret_value()
        await self.tg.call("setWebhook", payload)
        for lang, cmds in bt.BOT_COMMANDS.items():
            body: dict[str, Any] = {"commands": [{"command": c, "description": d} for c, d in cmds]}
            if lang == "kk":
                body["language_code"] = "kk"
            await self.tg.call("setMyCommands", body)
        for lang in ("ru", "kk"):  # описание до /start: не критично, ошибка не мешает запуску
            code = {"language_code": "kk"} if lang == "kk" else {}
            try:
                await self.tg.call("setMyDescription", {"description": bt.BOT_DESCRIPTION[lang], **code})
                await self.tg.call("setMyShortDescription",
                                   {"short_description": bt.BOT_SHORT_DESCRIPTION[lang], **code})
            except TelegramError:
                log.info("telegram_description_failed")
        await self.tg.call("setChatMenuButton", {"menu_button": {
            "type": "web_app", "text": bt.t("ru", "btn_open_app"), "web_app": {"url": f"{base}/app"}}})
        log.info("telegram_setup_done")

    # ---------------------------------------------------------------- вход

    async def accept(self, update: dict[str, Any]) -> bool:
        """Отметить update_id. False — уже обрабатывали (повтор Telegram)."""
        uid = update.get("update_id")
        if not isinstance(uid, int):
            return False
        async for session in self.db.session():
            await scope_system(session)
            return await Repo(session).mark_update_processed(uid)
        return False

    async def process(self, update: dict[str, Any]) -> None:
        try:
            async for session in self.db.session():
                await scope_system(session)
                if "callback_query" in update:
                    await self._callback(session, update["callback_query"])
                elif "message" in update:
                    await self._message(session, update["message"])
                elif "my_chat_member" in update:
                    await self._chat_member(session, update["my_chat_member"])
        except Exception as exc:  # noqa: BLE001
            log.error("bot_update_failed", error=type(exc).__name__)

    # ---------------------------------------------------------------- помощники

    def _ctx(self, session: Any, f: m.Family, rel: m.Relative) -> FamilyCtx:
        return FamilyCtx(session=session, settings=self.settings, media=self.media, now=self.clock(),
                         family=f, me=rel)

    async def _send(self, chat_id: int, text: str, rows: list[list[Btn]] | None = None,
                    markup: dict[str, Any] | None = None) -> None:
        payload: dict[str, Any] = {"chat_id": chat_id, "text": text[:MAX_TEXT],
                                   "link_preview_options": {"is_disabled": True}}
        if rows:
            payload["reply_markup"] = keyboard(rows)
        elif markup:
            payload["reply_markup"] = markup
        try:
            await self.tg.call("sendMessage", payload)
        except TelegramError:
            log.warning("bot_send_failed")

    async def _edit(self, chat_id: int, message_id: int, text: str, rows: list[list[Btn]] | None = None) -> None:
        try:
            await self.tg.call("editMessageText", {"chat_id": chat_id, "message_id": message_id,
                                                   "text": text[:MAX_TEXT], "reply_markup": keyboard(rows or [])})
        except TelegramError:
            log.info("bot_edit_failed")

    def _open_app(self, lang: str, start: str | None = None) -> list[list[Btn]]:
        url = miniapp_link(self.settings, start)
        return [[Btn(bt.t(lang, "btn_open_app"), url=url)]] if url else []

    def _limited(self, scope: str, subject: int) -> bool:
        if not self.settings.rate_limit_enabled:
            return False
        return self.limiter.hit(f"bot:{scope}:{subject}", RULES[scope]) is not None

    async def _linked(self, session: Any, tg_id: int) -> tuple[m.Family, m.Relative] | None:
        repo = Repo(session)
        rel = await repo.relative_by_telegram(tg_id)
        if rel is None:
            return None
        f = await repo.family(rel.family_id)
        return (f, rel) if f is not None else None

    # ---------------------------------------------------------------- сообщения

    async def _message(self, session: Any, msg: dict[str, Any]) -> None:
        chat = msg.get("chat") or {}
        user = msg.get("from") or {}
        chat_id, tg_id = chat.get("id"), user.get("id")
        if not isinstance(chat_id, int) or not isinstance(tg_id, int) or user.get("is_bot"):
            return
        private = chat.get("type") == "private"
        text = (msg.get("text") or "").strip()
        linked = await self._linked(session, tg_id)
        lang = _lang(linked[1] if linked else None, user)

        if text.startswith("/"):
            cmd, _, arg = text.partition(" ")
            cmd = cmd.split("@", 1)[0].lower()
            if cmd == "/start":
                await self._start(session, msg, arg.strip(), linked, private)
            elif cmd == "/myid" and private:
                await self._send(chat_id, f"Ваш Telegram id: {tg_id}")
            elif cmd == "/admin" and private:
                await self._admin(session, chat_id, tg_id)
            elif linked is None:
                await self._send(chat_id, bt.t(lang, "start"), self._onboarding_rows(lang))
            elif cmd == "/today":
                await self._today(session, chat_id, *linked)
            elif cmd == "/report":
                await self._report(session, chat_id, *linked)
            elif cmd == "/week":
                await self._report(session, chat_id, *linked, period="week")
            elif cmd == "/calendar":
                await self._calendar(chat_id, *linked)
            elif cmd == "/tasks":
                await self._tasks(session, chat_id, *linked)
            elif cmd == "/family":
                await self._family(chat_id, *linked)
            elif cmd == "/logout":
                await self._logout_ask(chat_id, *linked)
            else:
                await self._help(chat_id, lang)
            return
        if not private:
            return  # в семейной группе бот только публикует уведомления
        if linked is None:
            await self._unlinked_message(session, msg, text, lang)
            return
        f, rel = linked
        action = bm.menu_action(text) if text else None
        if action == "today":
            await self._today(session, chat_id, f, rel)
        elif action == "calendar":
            await self._calendar(chat_id, f, rel)
        elif action == "tasks":
            await self._tasks(session, chat_id, f, rel)
        elif action == "report":
            await self._report(session, chat_id, f, rel)
        elif "video_note" in msg or "video" in msg:
            await self._video(session, chat_id, f, rel, msg)
        elif "voice" in msg or "audio" in msg:
            await self._voice(session, chat_id, f, rel, msg)
        elif "photo" in msg:
            await self._photo(session, chat_id, f, rel, msg)
        elif text:
            day = self._take_day(tg_id)
            await self._intake(session, chat_id, f, rel, text=(bm.date_prefix(day) if day else "") + text,
                               source=text if day else None)

    async def _start(self, session: Any, msg: dict[str, Any], code: str,
                     linked: tuple[m.Family, m.Relative] | None, private: bool) -> None:
        chat_id = msg["chat"]["id"]
        user = msg.get("from") or {}
        lang = _lang(linked[1] if linked else None, user)
        if not code:
            if linked:
                await self._help(chat_id, lang)
            else:
                await self._send(chat_id, bt.t(lang, "start"), self._onboarding_rows(lang))
            return
        if not private:
            # /start <код> в группе от участника этой семьи: группа становится семейным чатом.
            norm = normalize_family_code(code)
            fam = await Repo(session).family_by_code(norm) if norm else None
            if fam is not None and linked is not None and linked[0].id == fam.id:
                fam.chat_id = chat_id
                await Repo(session).audit(action="family.chat_linked", actor_type="relative",
                                          actor_id=linked[1].id, family_id=fam.id)
                await self._send(chat_id, bt.t(lang, "linked", name=fam.elder_name))
            return
        if self._limited("auth", user["id"]):
            return
        ctx = Ctx(session=session, settings=self.settings, media=self.media, now=self.clock())
        try:
            rel = await family.attach_relative(ctx, code, telegram_id=user["id"],
                                               name=str(user.get("first_name") or "—"), lang=user.get("language_code"))
        except AppError:
            await self._send(chat_id, bt.t(lang, "bad_code"))
            return
        f = await Repo(session).family(rel.family_id)
        if f is None:
            return
        await self._send(chat_id, bt.t(rel.language, "linked", name=f.elder_name))
        await self._help(chat_id, rel.language)

    # ---------------------------------------------------------------- семья прямо в чате

    def _onboarding_rows(self, lang: str) -> list[list[Btn]]:
        return [[Btn(bt.t(lang, "btn_new_family"), callback_data="f:new")],
                [Btn(bt.t(lang, "btn_have_code"), callback_data="f:code")]]

    def _onboarding_state(self, tg_id: int) -> tuple[str | None, datetime] | None:
        state = self._onboarding.get(tg_id)
        if state is not None and self.clock() - state[1] > PENDING_DAY_TTL:
            self._onboarding.pop(tg_id, None)
            return None
        return state

    async def _unlinked_message(self, session: Any, msg: dict[str, Any], text: str, lang: str) -> None:
        """Пишет человек без семьи: шаг создания семьи, код семьи или подсказка с кнопками."""
        chat_id, tg_id = msg["chat"]["id"], msg["from"]["id"]
        state = self._onboarding_state(tg_id)
        if state is not None and state[0] is None and text:
            name = " ".join(text.split())
            if len(name) > 60:
                await self._send(chat_id, bt.t(lang, "bad_name"))
                return
            self._onboarding[tg_id] = (name, self.clock())
            await self._send(chat_id, bt.t(lang, "ask_elder_lang", name=name),
                             [[Btn("Қазақша", callback_data="f:lang:kk"), Btn("Русский", callback_data="f:lang:ru")]])
            return
        if text and normalize_family_code(text) is not None:
            await self._start(session, msg, text, None, True)
            return
        await self._send(chat_id, bt.t(lang, "not_linked"), self._onboarding_rows(lang))

    async def _onboarding_callback(self, session: Any, user: dict[str, Any], parts: list[str], chat_id: Any) -> str:
        tg_id = int(user.get("id") or 0)
        lang = _lang(None, user)
        if not isinstance(chat_id, int) or not tg_id:
            return ""
        if parts[1:] == ["code"]:
            self._onboarding.pop(tg_id, None)
            await self._send(chat_id, bt.t(lang, "ask_code"))
        elif parts[1:] == ["new"]:
            self._onboarding[tg_id] = (None, self.clock())
            await self._send(chat_id, bt.t(lang, "ask_elder_name"))
        elif len(parts) == 3 and parts[1] == "lang" and parts[2] in ("kk", "ru"):
            state = self._onboarding_state(tg_id)
            if state is None or not state[0]:
                self._onboarding[tg_id] = (None, self.clock())
                await self._send(chat_id, bt.t(lang, "ask_elder_name"))
                return ""
            if self._limited("families", tg_id):
                return bt.t(lang, "agent_down")
            ctx = Ctx(session=session, settings=self.settings, media=self.media, now=self.clock())
            body = s.NewFamilyIn(elder_name=state[0], language=parts[2],  # type: ignore[arg-type]
                                 relative_name=str(user.get("first_name") or "—")[:60], ui_language=lang,
                                 consent=True)
            f, rel = await family.create(ctx, body, bot_telegram_id=tg_id)
            self._onboarding.pop(tg_id, None)
            base = str(self.settings.public_base_url).rstrip("/")
            await self._send(chat_id, bt.t(lang, "family_created", code=f.code, name=f.elder_name,
                                           elder_url=f"{base}/e/{family.elder_token_of(f)}"))
            await self._help(chat_id, rel.language)
        return ""

    # ---------------------------------------------------------------- семья и выход

    async def _family(self, chat_id: int, f: m.Family, rel: m.Relative) -> None:
        """Код семьи, ссылка-приглашение и кто получает оповещения."""
        lang = rel.language
        invite_url = f"https://t.me/{self.settings.bot_username}?start={f.code}" if self.settings.bot_username else ""
        members = []
        for i, r in enumerate(sorted(f.relatives, key=lambda r: (r.notify_order, r.id)), 1):
            tg_state = bt.t(lang, "member_tg" if r.telegram_id else "member_no_tg")
            you = f" ({bt.t(lang, 'member_you')})" if r.id == rel.id else ""
            members.append(f"{i}. {r.name}{you} · {tg_state}")
        text = bt.t(lang, "family_info", elder=f.elder_name, code=f.code, members="\n".join(members),
                    invite=bt.t(lang, "family_invite", url=invite_url) if invite_url else "")
        rows: list[list[Btn]] = []
        if invite_url:
            share = (f"https://t.me/share/url?url={quote(invite_url, safe='')}"
                     f"&text={quote(bt.t(lang, 'share_text', elder=f.elder_name, code=f.code), safe='')}")
            rows.append([Btn(bt.t(lang, "btn_share"), url=share)])
        await self._send(chat_id, text, rows + self._open_app(lang, "family"))

    async def _logout_ask(self, chat_id: int, f: m.Family, rel: m.Relative) -> None:
        await self._send(chat_id, bt.t(rel.language, "logout_confirm", name=f.elder_name),
                         [[Btn(bt.t(rel.language, "btn_logout_yes"), callback_data="lo:y"),
                           Btn(bt.t(rel.language, "btn_logout_no"), callback_data="lo:n")]])

    async def _logout_callback(self, session: Any, linked: tuple[m.Family, m.Relative] | None, answer: str,
                               chat_id: Any, message_id: Any) -> None:
        can_edit = isinstance(chat_id, int) and isinstance(message_id, int)
        if linked is None:  # уже вышли (например, из приложения): просто убрать кнопки
            if can_edit:
                await self._edit(chat_id, message_id, bt.t("ru", "logged_out"))
            return
        _, rel = linked
        if answer != "y":
            if can_edit:
                await self._edit(chat_id, message_id, bt.t(rel.language, "logout_kept"))
            return
        tg_id = await family.logout_telegram(Repo(session), rel)
        if can_edit:  # вопрос с кнопками больше не нужен: дальше идёт прощание
            try:
                await self.tg.call("deleteMessage", {"chat_id": chat_id, "message_id": message_id})
            except TelegramError:
                await self._edit(chat_id, message_id, bt.t(rel.language, "logged_out"))
        if tg_id is not None:
            await self.farewell(tg_id, rel.language)

    async def farewell(self, tg_id: int, lang: str) -> None:
        """После выхода: убрать меню внизу чата и предложить войти снова. Ошибки Telegram не мешают выходу."""
        for state in (self._pending_day, self._onboarding, self._pending_video):
            state.pop(tg_id, None)
        await self._send(tg_id, bt.t(lang, "logged_out"), markup={"remove_keyboard": True})
        await self._send(tg_id, bt.t(lang, "not_linked"), self._onboarding_rows(lang))

    async def _admin(self, session: Any, chat_id: int, tg_id: int) -> None:
        """Сводка для администратора из ADMIN_TELEGRAM_IDS. Остальным — как неизвестная команда."""
        if tg_id not in self.settings.admin_telegram_ids:
            log.warning("admin_denied")
            await Repo(session).audit(action="admin.denied", actor_type="bot", meta={"telegram_id": tg_id})
            await self._send(chat_id, bt.t("ru", "start"))
            return
        from app.services import admin

        now = self.clock()
        data = await admin.stats(session, now)
        await Repo(session).audit(action="admin.stats", actor_type="bot", meta={"telegram_id": tg_id})
        await self._send(chat_id, admin.render(data, now, rls=self.db.rls_active,
                                               encryption=bool(self.settings.field_encryption_keys)))

    async def _help(self, chat_id: int, lang: str) -> None:
        """Подсказка и постоянное меню внизу чата. Mini App открывается кнопкой меню бота."""
        await self._send(chat_id, bt.t(lang, "help"), markup=bm.reply_keyboard(lang))

    def _take_day(self, tg_id: int) -> date | None:
        found = self._pending_day.pop(tg_id, None)
        if found is None or self.clock() - found[1] > PENDING_DAY_TTL:
            return None
        return found[0]

    async def _day_parts(self, session: Any, f: m.Family, rel: m.Relative,
                         day: date) -> tuple[str, list[list[Btn]]]:
        fam = mapping.family(f)
        start = datetime.combine(day, datetime.min.time(), tzinfo=fam.zone)
        repo = Repo(session)
        tasks_ = [mapping.task(t) for t in await repo.tasks(f.id)]
        evs = [mapping.event(e) for e in await repo.events_between(f.id, start, start + timedelta(days=1))]
        return bm.day_view(fam, day, tasks_, evs, self.clock(), rel.language)

    async def _calendar(self, chat_id: int, f: m.Family, rel: m.Relative) -> None:
        today = self.clock().astimezone(mapping.family(f).zone).date()
        text, rows = bm.month_view(today.year, today.month, today, rel.language)
        await self._send(chat_id, text, rows)

    async def _tasks(self, session: Any, chat_id: int, f: m.Family, rel: m.Relative,
                     message_id: int | None = None) -> None:
        all_tasks = [mapping.task(t) for t in await Repo(session).tasks(f.id)]
        text, rows = bm.tasks_view(mapping.family(f), all_tasks, rel.language)
        rows = rows + self._open_app(rel.language)
        if message_id is None:
            await self._send(chat_id, text, rows)
        else:
            await self._edit(chat_id, message_id, text, rows)

    async def _mark_slot(self, ctx: FamilyCtx, task_id: int, ts: int) -> date:
        """«Сделано» из календаря или «Сегодня»: событие создаётся, если напоминания ещё не было."""
        f = ctx.family
        t = await ctx.repo.task(f.id, task_id)
        if t is None:
            raise NotFoundError("Задача не найдена")
        fam = mapping.family(f)
        task = mapping.task(t)
        at = datetime.fromtimestamp(ts, tz=fam.zone)
        day = at.date()
        today = ctx.now.astimezone(fam.zone).date()
        if day > today or not sched.occurs_on(task, day) or sched.slot_utc(task, day, fam.zone) != at:
            raise ConflictError("Это дело нельзя отметить", code="bad_slot")
        at_utc = sched.slot_utc(task, day, fam.zone)
        event_id = await ctx.repo.insert_event_if_absent(f.id, t.id, at_utc)
        if event_id is None:
            found = [e for e in await ctx.repo.events_between(f.id, at_utc, at_utc + timedelta(seconds=1))
                     if e.task_id == t.id]
            if not found:
                raise NotFoundError("Событие не найдено")
            event_id = found[0].id
        await events.relative_action(ctx.repo, f, ctx.relative, event_id, "done", ctx.now)
        return day

    async def _menu_callback(self, session: Any, ctx: FamilyCtx, parts: list[str], chat_id: Any,
                             message_id: Any) -> str:
        """Кнопки календаря, дня, задач и отчёта. Возвращает текст всплывающей подсказки."""
        f, rel = ctx.family, ctx.relative
        lang = rel.language
        can_edit = isinstance(chat_id, int) and isinstance(message_id, int)
        kind = parts[0]
        if kind == "c" and len(parts) == 3:
            if parts[1] == "m" and (ym := bm.parse_month(parts[2])):
                today = ctx.now.astimezone(mapping.family(f).zone).date()
                text, rows = bm.month_view(ym[0], ym[1], today, lang)
                if can_edit:
                    await self._edit(chat_id, message_id, text, rows)
            elif parts[1] == "d" and (day := bm.parse_day(parts[2])):
                text, rows = await self._day_parts(session, f, rel, day)
                if can_edit:
                    await self._edit(chat_id, message_id, text, rows)
            elif parts[1] == "a" and (day := bm.parse_day(parts[2])) and isinstance(chat_id, int):
                self._pending_day[rel.telegram_id or 0] = (day, ctx.now)
                await self._send(chat_id, bm.add_prompt(day, lang))
        elif kind == "s" and len(parts) == 3 and parts[1].isdigit() and parts[2].isdigit():
            day = await self._mark_slot(ctx, int(parts[1]), int(parts[2]))
            if can_edit:
                text, rows = await self._day_parts(session, f, rel, day)
                await self._edit(chat_id, message_id, text, rows)
            return bt.t(lang, "marked_done")
        elif kind == "t" and len(parts) == 3 and parts[2].isdigit():
            task_id = int(parts[2])
            if parts[1] == "r":
                await tasks.remind_now(ctx, task_id)
                return bt.t(lang, "reminded_now")
            if parts[1] in ("off", "on"):
                await tasks.patch(ctx, task_id, s.TaskPatchIn(active=parts[1] == "on"))
                if can_edit:
                    await self._tasks(session, chat_id, f, rel, message_id=message_id)
                return bt.t(lang, "task_on" if parts[1] == "on" else "task_off")
        elif kind == "r" and parts[1:] == ["week"] and isinstance(chat_id, int):
            await self._report(session, chat_id, f, rel, period="week")
        return ""

    async def _today(self, session: Any, chat_id: int, f: m.Family, rel: m.Relative) -> None:
        now = self.clock()
        repo = Repo(session)
        fam = mapping.family(f)
        from app.services.schedule import day_bounds

        start, end = day_bounds(f, now)
        tasks_ = [mapping.task(t) for t in await repo.tasks(f.id)]
        evs = [mapping.event(e) for e in await repo.events_between(f.id, start, end)]
        slots = sched.slots_between([t for t in tasks_ if t.active], fam, start, end)
        text = reporter.render_today(fam, tasks_, evs, rel.language, now, slots)
        _, rows = bm.day_view(fam, start.astimezone(fam.zone).date(), tasks_, evs, now, rel.language)
        await self._send(chat_id, text, rows)

    async def _report(self, session: Any, chat_id: int, f: m.Family, rel: m.Relative, *,
                      period: str = "day") -> None:
        now = self.clock()
        lang = "kk" if rel.language == "kk" else "ru"
        report = await reports.build(Repo(session), f, "week" if period == "week" else "day", lang, now)
        rows: list[list[Btn]] = []
        if period != "week":
            rows.append([Btn(bt.t(lang, "btn_week"), callback_data="r:week")])
        if u := miniapp_link(self.settings, f"report_{period}"):
            rows.append([Btn(bt.t(lang, "btn_more"), url=u)])
        await self._send(chat_id, reporter.render_evening(mapping.family(f), report, lang, now), rows)

    # ---------------------------------------------------------------- черновики из сообщений

    def _draft_rows(self, d: m.Draft, lang: str) -> list[list[Btn]]:
        parsed = d.parsed or {}
        rows: list[list[Btn]] = []
        if parsed.get("question") and parsed.get("options"):
            rows.append([Btn(o, callback_data=f"d:a:{d.id}:{i}") for i, o in enumerate(parsed["options"][:4])])
        edit_url = miniapp_link(self.settings, f"draft_{d.id}")
        if not parsed.get("tasks"):  # подтверждать нечего
            rows.append([Btn(bt.t(lang, "btn_cancel"), callback_data=f"d:x:{d.id}")])
            return rows
        row = [Btn(bt.t(lang, "btn_confirm"), callback_data=f"d:c:{d.id}")]
        if edit_url:
            row.append(Btn(bt.t(lang, "btn_edit"), url=edit_url))
        row.append(Btn(bt.t(lang, "btn_cancel"), callback_data=f"d:x:{d.id}"))
        rows.append(row)
        return rows

    def _draft_text(self, d: m.Draft, f: m.Family, lang: str) -> str:
        draft = ia.Draft.from_json(d.parsed)
        return ia.render_draft_message(draft, mapping.family(f), lang)

    async def _intake(self, session: Any, chat_id: int, f: m.Family, rel: m.Relative, *, text: str = "",
                      image_url: str | None = None, source: str | None = None) -> None:
        if self._limited("drafts", rel.telegram_id or 0):
            await self._send(chat_id, bt.t(rel.language, "agent_down"))
            return
        ctx = self._ctx(session, f, rel)
        if image_url is None and source is None and (quick := ia.small_talk(text, rel.language)):
            await self._send(chat_id, quick)
            return
        try:
            d = await drafts.create(ctx, text=text, image_url=image_url, source=source)
        except AppError:
            await self._send(chat_id, bt.t(rel.language, "agent_down"), self._open_app(rel.language))
            return
        await self._show_draft(session, chat_id, f, rel, d)

    async def _show_draft(self, session: Any, chat_id: int, f: m.Family, rel: m.Relative, d: m.Draft) -> None:
        """Черновик с задачами — карточка с кнопками; разговор или вопрос о дне — обычный ответ."""
        parsed = d.parsed or {}
        if parsed.get("tasks") or parsed.get("question"):
            await self._send(chat_id, self._draft_text(d, f, rel.language), self._draft_rows(d, rel.language))
            return
        d.status = "rejected"  # подтверждать нечего: черновик не висит в списке ожидающих
        reply = str(parsed.get("reply") or "").strip()
        if parsed.get("intent") == "status":
            if reply:
                await self._send(chat_id, reply)
            await self._today(session, chat_id, f, rel)
            return
        await self._send(chat_id, reply or bt.t(rel.language, "help"))

    async def _voice(self, session: Any, chat_id: int, f: m.Family, rel: m.Relative, msg: dict[str, Any]) -> None:
        media = msg.get("voice") or msg.get("audio") or {}
        try:
            data = await self.tg.download(str(media.get("file_id")), self.settings.max_upload_bytes)
        except TelegramError:
            await self._send(chat_id, bt.t(rel.language, "agent_down"))
            return
        caption = (msg.get("caption") or "").strip()
        if caption:  # голос для карточки «Кто это?»: подпись = имя на карточке
            card = await Repo(session).card_by_name(f.id, caption[:60])
            if card is None:
                await self._send(chat_id, bt.t(rel.language, "card_missing", caption=caption[:60]))
                return
            try:
                await cards.set_voice(self._ctx(session, f, rel), card, data)
            except AppError:
                await self._send(chat_id, bt.t(rel.language, "agent_down"))
                return
            await self._send(chat_id, bt.t(rel.language, "voice_saved", name=card.name, elder=f.elder_name))
            return
        if self._limited("voice", rel.telegram_id or 0):
            return
        await self._send(chat_id, bt.t(rel.language, "listening"))
        day = self._take_day(rel.telegram_id or 0)
        try:
            heard, draft = await ia.intake_voice(mapping.family(f), data, "voice.ogg", now=self.clock(),
                                                 relative_lang=rel.language,
                                                 prefix=bm.date_prefix(day) if day else "")
        except ia.AgentUnavailable:
            await self._send(chat_id, bt.t(rel.language, "agent_down"), self._open_app(rel.language))
            return
        d = m.Draft(family_id=f.id, relative_id=rel.id, parsed=draft.to_json(), status="pending",
                    source_text=heard[:4000])
        session.add(d)
        await session.flush()
        await Repo(session).audit(action="draft.create", actor_type="relative", actor_id=rel.id, family_id=f.id,
                                  target_type="draft", target_id=d.id, meta={"voice": True})
        await self._show_draft(session, chat_id, f, rel, d)

    async def _video(self, session: Any, chat_id: int, f: m.Family, rel: m.Relative, msg: dict[str, Any]) -> None:
        """Видео-кружок для карточки «Кто это?». С подписью — сразу в карточку с этим именем,
        без подписи (у кружка её не бывает) — бот спрашивает, чья это карточка."""
        media = msg.get("video_note") or msg.get("video") or {}
        file_id = str(media.get("file_id") or "")
        if not file_id:
            return
        if int(media.get("duration") or 0) > MAX_VIDEO_SECONDS:
            await self._send(chat_id, bt.t(rel.language, "video_too_long", elder=f.elder_name))
            return
        repo = Repo(session)
        caption = (msg.get("caption") or "").strip()
        if caption:
            card = await repo.card_by_name(f.id, caption[:60])
            if card is None:
                await self._send(chat_id, bt.t(rel.language, "card_missing", caption=caption[:60]))
                return
            await self._save_video(session, chat_id, f, rel, card, file_id)
            return
        rows = [c for c in await repo.cards(f.id) if c.relative_id != rel.id]
        self._pending_video[rel.telegram_id or 0] = (file_id, self.clock())
        # Чаще всего кружок записывают о себе: «Это я» первой кнопкой, своя карточка создастся сама
        buttons = [[Btn(bt.t(rel.language, "video_me", name=rel.name), callback_data="v:me")]]
        buttons += [[Btn(c.name, callback_data=f"v:{c.id}")] for c in rows[:9]]
        await self._send(chat_id, bt.t(rel.language, "video_whose", elder=f.elder_name), buttons)

    async def _save_video(self, session: Any, chat_id: int, f: m.Family, rel: m.Relative, card: m.PeopleCard,
                          file_id: str, message_id: int | None = None) -> None:
        try:
            data = await self.tg.download(file_id, self.settings.max_upload_bytes)
            await cards.set_video(self._ctx(session, f, rel), card, data)
        except (TelegramError, AppError):
            await self._send(chat_id, bt.t(rel.language, "agent_down"))
            return
        text = bt.t(rel.language, "video_saved", name=card.name, elder=f.elder_name)
        if message_id is not None:
            await self._edit(chat_id, message_id, text)
        else:
            await self._send(chat_id, text)

    async def _video_callback(self, session: Any, f: m.Family, rel: m.Relative, card_id: int,
                              chat_id: Any, message_id: Any) -> str:
        pending = self._pending_video.pop(rel.telegram_id or 0, None)
        if pending is None or self.clock() - pending[1] > PENDING_DAY_TTL:
            return bt.t(rel.language, "video_expired")
        card = (await cards.mine(self._ctx(session, f, rel)) if card_id == 0
                else await Repo(session).card(f.id, card_id))
        if card is None or not isinstance(chat_id, int):
            return bt.t(rel.language, "video_expired")
        await self._save_video(session, chat_id, f, rel, card, pending[0],
                               message_id if isinstance(message_id, int) else None)
        return ""

    async def _photo(self, session: Any, chat_id: int, f: m.Family, rel: m.Relative, msg: dict[str, Any]) -> None:
        sizes = msg.get("photo") or []
        if not sizes:
            return
        best = max(sizes, key=lambda p: int(p.get("file_size") or 0) or int(p.get("width") or 0))
        try:
            data = await self.tg.download(str(best.get("file_id")), self.settings.max_upload_bytes)
            url = drafts.image_bytes_url(data, self.settings.max_upload_bytes)
        except (TelegramError, AppError):
            await self._send(chat_id, bt.t(rel.language, "agent_down"))
            return
        await self._send(chat_id, bt.t(rel.language, "reading"))
        caption = (msg.get("caption") or "").strip()[:1000]
        await self._intake(session, chat_id, f, rel, text=caption, image_url=url, source=caption or "[фото]")

    # ---------------------------------------------------------------- кнопки

    async def _callback(self, session: Any, cq: dict[str, Any]) -> None:
        user = cq.get("from") or {}
        data = str(cq.get("data") or "")
        msg = cq.get("message") or {}
        chat_id = (msg.get("chat") or {}).get("id")
        message_id = msg.get("message_id")
        toast = ""
        linked = await self._linked(session, int(user.get("id") or 0))
        try:
            if data in ("lo:y", "lo:n"):
                await self._logout_callback(session, linked, data[3:], chat_id, message_id)
                return
            if data.startswith("f:"):
                if linked is None:
                    toast = await self._onboarding_callback(session, user, data.split(":"), chat_id)
                return
            if linked is None:
                toast = bt.t(_lang(None, user), "bad_code")
                return
            f, rel = linked
            ctx = self._ctx(session, f, rel)
            parts = data.split(":")
            if len(parts) >= 3 and parts[0] == "d" and parts[2].isdigit():
                draft_id = int(parts[2])
                if parts[1] == "c":
                    d = await drafts.confirm(ctx, draft_id)
                    created = [t for t in await ctx.repo.tasks(f.id) if t.active]
                    first = sched.first_reminder_text([mapping.task(t) for t in created], mapping.family(f),
                                                      ctx.now, rel.language) if d.first_reminder else None
                    text = bt.t(rel.language, "saved", first=first or "").rstrip(". ") + "."
                    if isinstance(chat_id, int) and isinstance(message_id, int):
                        await self._edit(chat_id, message_id, text, self._open_app(rel.language))
                elif parts[1] == "x":
                    await drafts.reject(ctx, draft_id)
                    if isinstance(chat_id, int) and isinstance(message_id, int):
                        await self._edit(chat_id, message_id, bt.t(rel.language, "cancelled"))
                elif parts[1] == "a" and len(parts) == 4 and parts[3].isdigit():
                    d = await drafts.get(ctx, draft_id)
                    options = (d.parsed or {}).get("options", [])
                    idx = int(parts[3])
                    if idx < len(options):
                        d = await drafts.patch(ctx, draft_id, s.DraftPatchIn(answer=options[idx]))
                        if isinstance(chat_id, int) and isinstance(message_id, int):
                            await self._edit(chat_id, message_id, self._draft_text(d, f, rel.language),
                                             self._draft_rows(d, rel.language))
            elif len(parts) == 2 and parts[0] == "v" and (parts[1].isdigit() or parts[1] == "me"):
                card_ref = 0 if parts[1] == "me" else int(parts[1])
                toast = await self._video_callback(session, f, rel, card_ref, chat_id, message_id)
            elif parts[0] in ("c", "s", "t", "r"):
                toast = await self._menu_callback(session, ctx, parts, chat_id, message_id)
            elif len(parts) == 3 and parts[0] == "e" and parts[1] in ("done", "ill_call", "snooze") \
                    and parts[2].isdigit():
                await events.relative_action(ctx.repo, f, rel, int(parts[2]), parts[1], ctx.now)  # type: ignore[arg-type]
        except AppError as exc:
            toast = exc.message
        finally:
            try:
                body: dict[str, Any] = {"callback_query_id": cq.get("id")}
                if toast:
                    body["text"] = toast[:200]
                await self.tg.call("answerCallbackQuery", body)
            except TelegramError:
                log.info("callback_answer_failed")

    async def _chat_member(self, session: Any, upd: dict[str, Any]) -> None:
        """Бота удалили из семейной группы — забыть chat_id, чтобы не слать в пустоту."""
        chat = upd.get("chat") or {}
        status = ((upd.get("new_chat_member") or {}).get("status")) or ""
        if status in ("left", "kicked") and isinstance(chat.get("id"), int):
            from sqlalchemy import update

            await session.execute(update(m.Family).where(m.Family.chat_id == chat["id"]).values(chat_id=None))

