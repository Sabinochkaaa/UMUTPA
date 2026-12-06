"""Клиент Bot API и обработчик бота: ошибки Telegram, команды, фото, голос для карточек."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from app.services.telegram import BotApi, Btn, TelegramError, TelegramPermanent, TelegramRetryAfter, keyboard

from .conftest import Env
from .test_api import JPEG, OGG, init_data, link, new_family, new_task, sql, tick, webhook


def api(handler: Any) -> BotApi:
    return BotApi("1:T", transport=httpx.MockTransport(handler))


class TestBotApi:
    async def test_ok_and_errors(self) -> None:
        def handler(req: httpx.Request) -> httpx.Response:
            method = req.url.path.rsplit("/", 1)[-1]
            if method == "sendMessage":
                return httpx.Response(200, json={"ok": True, "result": {"message_id": 5}})
            if method == "flood":
                return httpx.Response(429, json={"ok": False, "error_code": 429, "parameters": {"retry_after": 7}})
            if method == "blocked":
                return httpx.Response(403, json={"ok": False, "error_code": 403, "description": "blocked"})
            if method == "boom":
                return httpx.Response(502, text="bad gateway")
            return httpx.Response(500, json={"ok": False, "error_code": 500})

        tg = api(handler)
        assert await tg.call("sendMessage", {}) == {"message_id": 5}
        with pytest.raises(TelegramRetryAfter) as exc:
            await tg.call("flood", {})
        assert exc.value.retry_after == 7
        with pytest.raises(TelegramPermanent):
            await tg.call("blocked", {})
        with pytest.raises(TelegramError):
            await tg.call("boom", {})
        with pytest.raises(TelegramError):
            await tg.call("other", {})
        await tg.aclose()

    async def test_download_limits(self) -> None:
        def handler(req: httpx.Request) -> httpx.Response:
            if req.url.path.endswith("/getFile"):
                size = 10 if b"small" in req.content else 10**9
                return httpx.Response(200, json={"ok": True, "result": {"file_path": "v/1.ogg", "file_size": size}})
            return httpx.Response(200, content=b"OggS1234")

        tg = api(handler)
        assert await tg.download("small") == b"OggS1234"
        with pytest.raises(TelegramPermanent):
            await tg.download("huge")

    async def test_network_error(self) -> None:
        def handler(req: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("down")

        with pytest.raises(TelegramError):
            await api(handler).call("sendMessage", {})

    def test_callback_data_is_trimmed(self) -> None:
        b = Btn("x" * 100, callback_data="я" * 64).as_json()
        assert len(b["text"]) == 64 and len(b["callback_data"].encode()) <= 64
        assert keyboard([[Btn("a", url="https://t.me/x")], []]) == {"inline_keyboard": [[{"text": "a",
                                                                                           "url": "https://t.me/x"}]]}


def msg(uid: int, chat: int, **body: Any) -> dict[str, Any]:
    return {"update_id": uid, "message": {"message_id": uid, "chat": {"id": chat, "type": "private"},
                                          "from": {"id": chat, "first_name": "Ерлан"}, **body}}


@pytest.mark.db
class TestBotFlows:
    async def test_commands_for_linked_relative(self, env: Env) -> None:
        fam = await new_family(env)
        await webhook(env, msg(1, 77, text=f"/start {fam['code']}"))
        await new_task(env, fam)
        await tick(env)
        await webhook(env, msg(2, 77, text="/today"))
        assert "Сегодня" in env.tg.sent()[-1]["text"]
        await webhook(env, msg(3, 77, text="/report"))
        assert "Итог дня" in env.tg.sent()[-1]["text"]
        await webhook(env, msg(4, 77, text="/help"))
        assert "Календарь" in env.tg.sent()[-1]["text"]
        await webhook(env, msg(5, 77, text="/start"))
        menu = env.tg.sent()[-1]["reply_markup"]
        assert menu["is_persistent"] and menu["keyboard"][0][0]["text"] == "📅 Сегодня"

    async def test_logout_from_bot(self, env: Env) -> None:
        fam = await new_family(env)
        await webhook(env, msg(1, 81, text=f"/start {fam['code']}"))
        await webhook(env, msg(2, 81, text="/logout"))
        ask = env.tg.sent()[-1]
        assert "Выйти из аккаунта" in ask["text"]
        buttons = [b["callback_data"] for b in ask["reply_markup"]["inline_keyboard"][0]]
        assert buttons == ["lo:y", "lo:n"]

        def cb(uid: int, data: str) -> dict[str, Any]:
            return {"update_id": uid, "callback_query": {"id": f"q{uid}", "data": data, "from": {"id": 81},
                                                         "message": {"message_id": 2, "chat": {"id": 81}}}}

        await webhook(env, cb(3, "lo:n"))
        assert "остаётесь" in env.tg.sent("editMessageText")[-1]["text"]
        await webhook(env, msg(4, 81, text="/today"))
        assert "Сегодня" in env.tg.sent()[-1]["text"]

        await webhook(env, cb(5, "lo:y"))
        assert env.tg.sent("deleteMessage")[-1]["message_id"] == 2
        bye, again = env.tg.sent()[-2:]
        assert "вышли" in bye["text"] and bye["reply_markup"] == {"remove_keyboard": True}
        assert again["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == "f:new"
        rows = await sql("SELECT count(*) FROM relatives WHERE telegram_id = 81")
        assert rows[0][0] == 0
        assert (await sql("SELECT count(*) FROM relatives WHERE name = 'Ерлан'"))[0][0] == 1  # остался в семье
        # после выхода команды просят код, Mini App тоже
        await webhook(env, msg(6, 81, text="/today"))
        assert env.tg.sent()[-1]["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == "f:new"
        r = await env.client.post("/api/auth/telegram", json={"init_data": init_data(env, 81)})
        assert r.json() == {"need_code": True}
        # вернуться — тем же кодом: занимает своё прежнее место
        await webhook(env, msg(7, 81, text=f"/start {fam['code']}"))
        assert (await sql("SELECT count(*) FROM relatives WHERE name = 'Ерлан'"))[0][0] == 1
        assert (await sql("SELECT count(*) FROM relatives WHERE telegram_id = 81"))[0][0] == 1

    async def test_family_command(self, env: Env) -> None:
        fam = await new_family(env)
        await webhook(env, msg(1, 82, text=f"/start {fam['code']}"))
        await webhook(env, msg(2, 82, text="/family"))
        out = env.tg.sent()[-1]
        assert fam["code"] in out["text"] and "Ерлан (вы)" in out["text"] and "Айгүл" in out["text"]

    async def test_logout_from_miniapp(self, env: Env) -> None:
        fam = await new_family(env)
        h = await link(env, fam, 83, "Ерлан")
        r = await env.client.delete("/api/family/me/telegram", headers=h)
        assert r.status_code == 204
        assert env.tg.sent()[-2]["reply_markup"] == {"remove_keyboard": True}
        r = await env.client.post("/api/auth/telegram", json={"init_data": init_data(env, 83)})
        assert r.json() == {"need_code": True}
        r = await env.client.get("/api/family", headers=fam["h"])
        assert any(x["name"] == "Ерлан" and not x["telegram_linked"] for x in r.json()["relatives"])

    async def test_menu_calendar_and_tasks_from_chat(self, env: Env) -> None:
        fam = await new_family(env)
        await webhook(env, msg(1, 90, text=f"/start {fam['code']}"))
        task = await new_task(env, fam, time="10:00")

        def cb(uid: int, data: str) -> dict[str, Any]:
            return {"update_id": uid, "callback_query": {"id": f"c{uid}", "from": {"id": 90}, "data": data,
                                                         "message": {"message_id": 500, "chat": {"id": 90}}}}

        # «Сегодня» из меню: дело ещё впереди, но его можно отметить
        await webhook(env, msg(2, 90, text="📅 Сегодня"))
        today = env.tg.sent()[-1]
        assert "10:00" in today["text"]
        mark = today["reply_markup"]["inline_keyboard"][0][0]["callback_data"]
        assert mark.startswith(f"s:{task['id']}:")
        await webhook(env, cb(3, mark))
        assert "Отмечено" in env.tg.sent("answerCallbackQuery")[-1]["text"]
        edited = env.tg.sent("editMessageText")[-1]
        assert "✅ 10:00" in edited["text"]
        assert not any(b["callback_data"].startswith("s:") for row in edited["reply_markup"]["inline_keyboard"]
                       for b in row if "callback_data" in b)
        # повторное нажатие безопасно
        await webhook(env, cb(4, mark))
        # подделанный слот не принимается
        await webhook(env, cb(5, f"s:{task['id']}:12345"))
        assert "нельзя" in env.tg.sent("answerCallbackQuery")[-1]["text"]

        # календарь: месяц, листание, день в будущем, добавление на дату
        await webhook(env, msg(6, 90, text="🗓 Календарь"))
        cal = env.tg.sent()[-1]["reply_markup"]["inline_keyboard"]
        assert cal[0][1]["text"] == "Декабрь 2026"
        assert any(b["text"] == "·7·" for row in cal for b in row)
        await webhook(env, cb(7, "c:m:2027-01"))
        assert env.tg.sent("editMessageText")[-1]["reply_markup"]["inline_keyboard"][0][1]["text"] == "Январь 2027"
        await webhook(env, cb(8, "c:d:2026-12-09"))
        day = env.tg.sent("editMessageText")[-1]
        assert "⏳ 10:00" in day["text"]
        buttons = [b["callback_data"] for row in day["reply_markup"]["inline_keyboard"] for b in row]
        assert not any(b.startswith("s:") for b in buttons) and "c:a:2026-12-09" in buttons
        await webhook(env, cb(9, "c:a:2026-12-09"))
        assert "9 декабря" in env.tg.sent()[-1]["text"]
        await webhook(env, msg(10, 90, text="в 15:00 позвонить врачу"))
        assert "недоступен" in env.tg.sent()[-1]["text"]  # без ключа OpenAI агент недоступен, но поток не падает

        # задачи: напомнить сейчас, выключить, включить
        await webhook(env, msg(11, 90, text="📋 Задачи"))
        rows = env.tg.sent()[-1]["reply_markup"]["inline_keyboard"]
        assert rows[0][0]["callback_data"] == f"t:r:{task['id']}"
        await webhook(env, cb(12, f"t:r:{task['id']}"))
        assert "телефон" in env.tg.sent("answerCallbackQuery")[-1]["text"]
        await webhook(env, cb(13, f"t:off:{task['id']}"))
        assert "💤" in env.tg.sent("editMessageText")[-1]["text"]
        listed = (await env.client.get("/api/tasks", headers=fam["h"])).json()
        assert listed[0]["active"] is False
        await webhook(env, cb(14, f"t:on:{task['id']}"))
        assert "🔔" in env.tg.sent("editMessageText")[-1]["text"]

        # отчёт с кнопкой «за неделю»
        await webhook(env, msg(15, 90, text="📊 Отчёт"))
        assert env.tg.sent()[-1]["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == "r:week"
        await webhook(env, cb(16, "r:week"))
        assert "недели" in env.tg.sent()[-1]["text"]

    async def test_code_as_plain_message_and_bad_code(self, env: Env) -> None:
        fam = await new_family(env)
        await webhook(env, msg(1, 78, text="ZZZZZZ"))
        assert "не найден" in env.tg.sent()[-1]["text"]
        await webhook(env, msg(2, 78, text=fam["code"]))
        assert "Готово" in env.tg.sent()[-2]["text"]
        assert env.tg.sent()[-1]["reply_markup"]["keyboard"]  # сразу после входа — меню внизу чата

    async def test_card_voice_by_caption(self, env: Env) -> None:
        fam = await new_family(env)
        await webhook(env, msg(1, 79, text=f"/start {fam['code']}"))
        await env.client.post("/api/cards", json={"name": "Дана"}, headers=fam["h"])
        env.tg.files["v1"] = OGG
        await webhook(env, msg(2, 79, voice={"file_id": "v1"}, caption="дана"))
        assert "Дана" in env.tg.sent()[-1]["text"]
        cards = (await env.client.get("/api/cards", headers=fam["h"])).json()
        assert cards[0]["voice_recorded"] is True
        await webhook(env, msg(3, 79, voice={"file_id": "v1"}, caption="Нет такой"))
        assert "Нет такой" in env.tg.sent()[-1]["text"]

    async def test_voice_and_photo_without_ai(self, env: Env) -> None:
        fam = await new_family(env)
        await webhook(env, msg(1, 80, text=f"/start {fam['code']}"))
        env.tg.files["v"] = OGG
        env.tg.files["p"] = JPEG
        await webhook(env, msg(2, 80, voice={"file_id": "v"}))
        assert "недоступен" in env.tg.sent()[-1]["text"]
        await webhook(env, msg(3, 80, photo=[{"file_id": "p", "file_size": 10}]))
        assert "недоступен" in env.tg.sent()[-1]["text"]
        await webhook(env, msg(4, 80, photo=[{"file_id": "missing", "file_size": 10}]))
        assert "недоступен" in env.tg.sent()[-1]["text"]

    async def test_group_chat_link_and_bot_removed(self, env: Env) -> None:
        fam = await new_family(env)
        await webhook(env, msg(1, 81, text=f"/start {fam['code']}"))
        group = {"update_id": 2, "message": {"message_id": 2, "chat": {"id": -100, "type": "group"},
                                             "from": {"id": 81}, "text": f"/start@umutpa_bot {fam['code']}"}}
        await webhook(env, group)
        from .test_api import sql

        assert [r.chat_id for r in await sql("SELECT chat_id FROM families")] == [-100]
        removed = {"update_id": 3, "my_chat_member": {"chat": {"id": -100}, "new_chat_member": {"status": "left"}}}
        await webhook(env, removed)
        assert [r.chat_id for r in await sql("SELECT chat_id FROM families")] == [None]

    async def test_callback_from_stranger_and_garbage(self, env: Env) -> None:
        cb = {"update_id": 5, "callback_query": {"id": "c", "from": {"id": 999}, "data": "e:done:1",
                                                 "message": {"message_id": 1, "chat": {"id": 999}}}}
        await webhook(env, cb)
        assert env.tg.sent("answerCallbackQuery")[-1]["text"]
        assert await webhook(env, {"no_update_id": True}) == 200
        r = await env.client.post("/tg/webhook", content=b"{not json", headers={
            "X-Telegram-Bot-Api-Secret-Token": "w" * 40, "Content-Type": "application/json"})
        assert r.status_code == 400

    async def test_setup_registers_webhook_and_menu(self, env: Env) -> None:
        await env.app.state.bot.setup()  # type: ignore[attr-defined]
        calls = {name: payload for name, payload in env.tg.calls}
        assert calls["setWebhook"]["url"].endswith("/tg/webhook")
        assert calls["setWebhook"]["secret_token"] == "w" * 40
        assert set(calls["setWebhook"]["allowed_updates"]) == {"message", "callback_query", "my_chat_member"}
        assert calls["setChatMenuButton"]["menu_button"]["type"] == "web_app"


def test_miniapp_link_without_short_name_uses_main_app():
    from app.core.config import Settings
    from app.services.notify import miniapp_link

    base = {"database_url": "postgresql+asyncpg://a:b@localhost/c", "jwt_secret": "x" * 40}
    assert miniapp_link(Settings(**base)) is None
    s = Settings(**base, bot_username="umutpa_bot")
    assert miniapp_link(s, "task_5") == "https://t.me/umutpa_bot?startapp=task_5"
    assert miniapp_link(s) == "https://t.me/umutpa_bot?startapp"
    s2 = Settings(**base, bot_username="umutpa_bot", miniapp_short_name="app")
    assert miniapp_link(s2, "report_day") == "https://t.me/umutpa_bot/app?startapp=report_day"


@pytest.mark.db
class TestBotConversation:
    async def test_chat_status_and_small_talk(self, env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
        from app.agents import intake as ia

        async def intake(family: Any, *, text: str = "", image_data_url: str | None = None, now: Any,
                         relative_lang: str | None = None) -> ia.Draft:
            if "мама" in text:
                return ia.Draft(tasks=[], question="", options=[], reply="Сейчас покажу.", reply_lang="ru",
                                intent="status")
            return ia.Draft(tasks=[], question="", options=[], reply="Я напоминаю голосом и сообщаю семье.",
                            reply_lang="ru", intent="chat")

        monkeypatch.setattr(ia, "intake", intake)
        fam = await new_family(env)
        await webhook(env, msg(1, 91, text=f"/start {fam['code']}"))
        await new_task(env, fam)

        await webhook(env, msg(2, 91, text="Привет!"))
        assert env.tg.sent()[-1]["text"].startswith("Здравствуйте")
        await webhook(env, msg(3, 91, text="спасибо"))
        assert "Пожалуйста" in env.tg.sent()[-1]["text"]

        await webhook(env, msg(4, 91, text="Что ты умеешь?"))
        assert env.tg.sent()[-1]["text"] == "Я напоминаю голосом и сообщаю семье."
        await webhook(env, msg(5, 91, text="Как там мама сегодня?"))
        assert env.tg.sent()[-2]["text"] == "Сейчас покажу."
        assert "Сегодня" in env.tg.sent()[-1]["text"]
        from .test_api import sql

        assert {r.status for r in await sql("SELECT status FROM drafts")} == {"rejected"}  # подтверждать нечего

    def test_small_talk_does_not_swallow_requests(self) -> None:
        from app.agents import intake as ia

        assert ia.small_talk("Сәлем", "kk") is not None
        assert ia.small_talk("Привет, напомни маме в 9 таблетку", "ru") is None
        assert ia.small_talk("Здравствуйте, мама пьёт таблетки утром и вечером каждый день", "ru") is None


@pytest.mark.db
class TestBotOnboarding:
    async def test_create_family_in_chat(self, env: Env) -> None:
        def cb(uid: int, data: str) -> dict[str, Any]:
            return {"update_id": uid, "callback_query": {"id": f"c{uid}", "from": {"id": 92, "first_name": "Медет"},
                                                         "data": data, "message": {"message_id": 1, "chat": {"id": 92}}}}

        await webhook(env, msg(1, 92, text="Привет"))
        first = env.tg.sent()[-1]
        assert "нужна семья" in first["text"]
        assert first["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == "f:new"
        await webhook(env, cb(2, "f:new"))
        assert "Как обращаться" in env.tg.sent()[-1]["text"]
        await webhook(env, msg(3, 92, text="бабушка Роза"))
        ask = env.tg.sent()[-1]
        assert "бабушка Роза" in ask["text"] and "соглашаетесь" in ask["text"]
        await webhook(env, cb(4, "f:lang:ru"))
        created = env.tg.sent()[-2]["text"]
        assert "Семья создана" in created and "/e/" in created
        assert env.tg.sent()[-1]["reply_markup"]["keyboard"]  # меню внизу чата
        from .test_api import sql

        rows = await sql("SELECT f.elder_name, f.language, r.telegram_id, r.name FROM families f "
                         "JOIN relatives r ON r.family_id = f.id")
        assert [(r.elder_name, r.language, r.telegram_id, r.name) for r in rows] == [("бабушка Роза", "ru", 92, "Медет")]
        # теперь человек в семье: «Сегодня» работает, повторное создание отклоняется
        await webhook(env, msg(5, 92, text="📅 Сегодня"))
        assert "Сегодня" in env.tg.sent()[-1]["text"]
        await webhook(env, cb(6, "f:lang:ru"))
        assert len(await sql("SELECT id FROM families")) == 1

    async def test_have_code_and_lang_without_name(self, env: Env) -> None:
        fam = await new_family(env)
        cbq = {"update_id": 1, "callback_query": {"id": "c", "from": {"id": 93}, "data": "f:code",
                                                  "message": {"message_id": 1, "chat": {"id": 93}}}}
        await webhook(env, cbq)
        assert "код семьи" in env.tg.sent()[-1]["text"]
        await webhook(env, msg(2, 93, text=fam["code"]))
        assert "Готово" in env.tg.sent()[-2]["text"]
        cbq2 = {"update_id": 3, "callback_query": {"id": "d", "from": {"id": 94}, "data": "f:lang:kk",
                                                   "message": {"message_id": 1, "chat": {"id": 94}}}}
        await webhook(env, cbq2)
        assert "Как обращаться" in env.tg.sent()[-1]["text"]


@pytest.mark.db
class TestAdmin:
    async def test_admin_stats_only_for_allowlisted(self, env: Env) -> None:
        fam = await new_family(env)
        await webhook(env, msg(1, 95, text=f"/start {fam['code']}"))
        await new_task(env, fam)
        await webhook(env, msg(2, 96, text="/myid"))
        assert env.tg.sent()[-1]["text"] == "Ваш Telegram id: 96"
        await webhook(env, msg(3, 96, text="/admin"))
        assert "Админ" not in env.tg.sent()[-1]["text"]
        env.app.state.settings.admin_telegram_ids = [96]  # type: ignore[attr-defined]
        await webhook(env, msg(4, 96, text="/admin"))
        text = env.tg.sent()[-1]["text"]
        assert "Админ-сводка" in text and "Семьи: 1" in text and "Активные задачи: 1" in text
        assert "RLS включён" in text
        assert "Сәуле" not in text and fam["code"] not in text  # ни имён, ни кодов
        from .test_api import sql

        actions = [r.action for r in await sql("SELECT action FROM audit_log WHERE action LIKE 'admin.%' ORDER BY id")]
        assert actions == ["admin.denied", "admin.stats"]


@pytest.mark.db
class TestAppRoleSwitch:
    async def test_owner_connection_switches_to_rls_role(self, migrated_db: str) -> None:
        from sqlalchemy import text as sql_text

        from app.db.session import Database, scope_system

        from .conftest import TEST_DATABASE_URL, make_settings

        owner = Database(make_settings(database_url=TEST_DATABASE_URL, db_disable_prepared_statements=True))
        try:
            assert await owner.init_role() is True
            async for session in owner.session():
                assert (await session.execute(sql_text("SELECT current_user"))).scalar() == "app_backend"
                await session.execute(sql_text("SELECT count(*) FROM families"))
            async for session in owner.session():
                await scope_system(session)
                assert (await session.execute(sql_text("SELECT current_user"))).scalar() == "app_backend"
        finally:
            await owner.dispose()
        off = Database(make_settings(database_url=TEST_DATABASE_URL, db_set_role=""))
        try:
            assert await off.init_role() is False and off.rls_active is False
        finally:
            await off.dispose()
