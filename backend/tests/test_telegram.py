"""Клиент Bot API и обработчик бота: ошибки Telegram, команды, фото, голос для карточек."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from app.services.telegram import BotApi, Btn, TelegramError, TelegramPermanent, TelegramRetryAfter, keyboard

from .conftest import Env
from .test_api import JPEG, OGG, new_family, new_task, tick, webhook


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
        assert "/today" in env.tg.sent()[-1]["text"]
        await webhook(env, msg(5, 77, text="/start"))
        assert env.tg.sent()[-1]["reply_markup"]["inline_keyboard"][0][0]["url"].startswith("https://t.me/umutpa_bot")

    async def test_code_as_plain_message_and_bad_code(self, env: Env) -> None:
        fam = await new_family(env)
        await webhook(env, msg(1, 78, text="ZZZZZZ"))
        assert "не найден" in env.tg.sent()[-1]["text"]
        await webhook(env, msg(2, 78, text=fam["code"]))
        assert "Готово" in env.tg.sent()[-1]["text"]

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
