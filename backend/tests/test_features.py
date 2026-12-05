"""Вход по почте, лента календаря, письма вместо Telegram, видео-кружки на карточках."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest

from app.services import calendar_feed, email_auth
from app.services.mailer import LogMailer, ResendMailer, make_mailer
from app.services.scheduler import Scheduler

from .conftest import Env
from .test_api import new_family, new_task, sql, tick, webhook
from .test_telegram import msg

MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 300


def mailer(env: Env) -> LogMailer:
    m: Any = env.app
    assert isinstance(m.state.mailer, LogMailer)
    return m.state.mailer


def last_code(env: Env) -> str:
    text = mailer(env).sent[-1][2]
    return text.split(":", 1)[1].strip()[:6]


@pytest.mark.db
class TestEmailLogin:
    async def test_new_email_links_through_family_code_then_logs_in(self, env: Env) -> None:
        fam = await new_family(env)
        r = await env.client.post("/api/auth/email/start", json={"email": "Aigul@Example.com"})
        assert r.status_code == 204
        to, subject, _ = mailer(env).sent[-1]
        assert to == "aigul@example.com" and "код" in subject
        r = await env.client.post("/api/auth/email/verify", json={"email": "aigul@example.com", "code": "000000"
                                  if last_code(env) != "000000" else "111111"})
        assert r.status_code == 401 and r.json()["error"]["code"] == "bad_email_code"
        r = await env.client.post("/api/auth/email/verify", json={"email": "aigul@example.com",
                                                                  "code": last_code(env)})
        body = r.json()
        assert body["need_code"] is True and body["email_ticket"]
        who = (await env.client.post("/api/auth/code", json={"code": fam["code"]})).json()
        r = await env.client.post("/api/auth/code", json={"code": fam["code"], "relative_id": who["relatives"][0]["id"],
                                                           "email_ticket": body["email_ticket"]})
        assert r.status_code == 200
        # почта привязана: следующий вход — сразу токен
        await env.client.post("/api/auth/email/start", json={"email": "aigul@example.com", "ui_language": "kk"})
        assert "кіру" in mailer(env).sent[-1][1]
        r = await env.client.post("/api/auth/email/verify", json={"email": "AIGUL@example.com",
                                                                  "code": last_code(env)})
        h = {"Authorization": f"Bearer {r.json()['token']}"}
        assert (await env.client.get("/api/family", headers=h)).json()["me"]["email"] == "aigul@example.com"

    async def test_bad_ticket_and_bad_email(self, env: Env) -> None:
        fam = await new_family(env)
        r = await env.client.post("/api/auth/code", json={"code": fam["code"], "name": "X", "email_ticket": "junk"})
        assert r.status_code == 401
        r = await env.client.post("/api/auth/email/start", json={"email": "not-an-email"})
        assert r.status_code == 422

    async def test_my_email_in_family_settings(self, env: Env) -> None:
        a, b = await new_family(env), await new_family(env, "Басқа")
        r = await env.client.patch("/api/family", json={"email": "me@example.com"}, headers=a["h"])
        assert r.json()["me"]["email"] == "me@example.com"
        r = await env.client.patch("/api/family", json={"email": "ME@example.com"}, headers=b["h"])
        assert r.status_code == 409 and r.json()["error"]["code"] == "email_taken"
        r = await env.client.patch("/api/family", json={"email": ""}, headers=a["h"])
        assert r.json()["me"]["email"] is None

    async def test_email_not_configured_in_production_like_setup(self, env: Env) -> None:
        app: Any = env.app
        saved, app.state.mailer = app.state.mailer, None
        try:
            r = await env.client.post("/api/auth/email/start", json={"email": "a@example.com"})
            assert r.status_code == 503 and r.json()["error"]["code"] == "email_not_configured"
        finally:
            app.state.mailer = saved


def test_otp_windows_and_ticket() -> None:
    from datetime import UTC, datetime, timedelta

    from app.core.config import Settings
    from app.core.errors import UnauthorizedError

    st = Settings(_env_file=None)  # type: ignore[call-arg]
    now = datetime(2026, 12, 5, 10, 0, tzinfo=UTC)
    code = email_auth.code_for(st, "a@b.kz", now)
    assert email_auth.check_code(st, "A@B.kz ", code, now + timedelta(minutes=12))
    assert not email_auth.check_code(st, "a@b.kz", code, now + timedelta(minutes=25))
    t = email_auth.ticket(st, "a@b.kz", now)
    assert email_auth.read_ticket(st, t, now) == "a@b.kz"
    with pytest.raises(UnauthorizedError):
        email_auth.read_ticket(st, t, now + timedelta(hours=2))
    with pytest.raises(UnauthorizedError):
        email_auth.read_ticket(st, t[:-2] + "AA", now)


async def test_resend_mailer_posts_and_raises() -> None:
    import httpx

    from app.services.mailer import MailError

    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200 if b"ok@" in req.content else 422, json={})

    m = ResendMailer("re_test", "Umutpa <a@b.kz>", transport=httpx.MockTransport(handler))
    await m.send("ok@b.kz", "S", "T")
    assert seen[0].headers["authorization"] == "Bearer re_test"
    with pytest.raises(MailError):
        await m.send("bad@b.kz", "S", "T")
    await m.aclose()


def test_make_mailer_by_environment() -> None:
    from app.core.config import Settings

    assert isinstance(make_mailer(Settings(_env_file=None)), LogMailer)  # type: ignore[call-arg]


@pytest.mark.db
class TestSoon:
    async def test_elder_hears_10_and_5_minutes_before(self, env: Env) -> None:
        fam = await new_family(env)  # часы: 09:00 в Алматы
        await new_task(env, fam, title="Таңғы дәрі", time="09:20")
        poll = f"/api/elder/{fam['elder_token']}/poll"
        assert (await env.client.get(poll)).json()["soon"] is None  # за 20 минут — ещё рано
        env.clock.advance(minutes=11)  # 09:11, осталось 9 минут
        soon = (await env.client.get(poll)).json()["soon"]
        assert soon["lead"] == 10 and soon["title"] == "Таңғы дәрі"
        assert soon["text"] == "Сәуле апа, 10 минуттан кейін: Таңғы дәрі."
        env.clock.advance(minutes=5)  # 09:16, осталось 4 минуты
        soon2 = (await env.client.get(poll)).json()["soon"]
        assert soon2["lead"] == 5 and soon2["key"] != soon["key"]
        env.clock.advance(minutes=5)  # 09:21 — время пришло, дальше обычное напоминание
        assert (await env.client.get(poll)).json()["soon"] is None


class TestElderSchedule:
    async def test_schedule_for_phone_notifications(self, env: Env) -> None:
        fam = await new_family(env)  # 09:00 в Алматы, понедельник
        await new_task(env, fam, title="Таңғы дәрі", time="09:20")
        await new_task(env, fam, type="task", icon="walk", title="Серуен", time="08:00", urgent=False,
                       repeat={"type": "once", "date": "2026-12-07"})  # уже прошло — не нужно
        r = (await env.client.get(f"/api/elder/{fam['elder_token']}/schedule")).json()
        assert r["tz"] == "Asia/Almaty" and r["elder_name"] == "Сәуле апа"
        slots = r["slots"]
        assert [x["title"] for x in slots] == ["Таңғы дәрі"] * 4  # сегодня и ещё три дня
        assert slots[0]["at"].startswith("2026-12-07T04:20")
        assert slots[0]["soon_10"] == "Сәуле апа, 10 минуттан кейін: Таңғы дәрі."
        assert "5 минуттан" in slots[0]["soon_5"] and slots[0]["now"]
        assert (await env.client.get("/api/elder/bad-token-xxxxxxxxxxxxxxxx/schedule")).status_code == 404


class TestCalendarFeed:
    async def test_ics_subscription(self, env: Env) -> None:
        fam = await new_family(env)
        await new_task(env, fam, time="09:00", hint="Ақ қорап, ас үйде")
        await new_task(env, fam, type="meeting", icon="doctor", title="Дәрігер", time="15:00",
                       repeat={"type": "weekly", "days": [1, 3]}, urgent=False)
        await new_task(env, fam, type="task", icon="walk", title="Серуен", time="18:00",
                       repeat={"type": "once", "date": "2026-12-09"}, urgent=False)
        url = (await env.client.get("/api/family", headers=fam["h"])).json()["calendar_url"]
        assert url.startswith("/api/calendar/") and url.endswith(".ics")
        r = await env.client.get(url)
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/calendar")
        ics = r.text
        assert "BEGIN:VCALENDAR" in ics and "RRULE:FREQ=DAILY" in ics and "RRULE:FREQ=WEEKLY;BYDAY=MO,WE" in ics
        assert "DTSTART;TZID=Asia/Almaty:20261209T180000" in ics and "BEGIN:VALARM" in ics
        assert "TRIGGER:-PT10M" in ics and "TRIGGER:-PT5M" in ics and "TRIGGER:PT0M" in ics
        assert "Ақ қорап\\, ас үйде" in ics
        assert (await env.client.get(url.replace(".ics", "0.ics"))).status_code in (404, 422)
        # новая ссылка экрана пожилого меняет и ссылку календаря
        await env.client.post("/api/family/elder-link/rotate", headers=fam["h"])
        assert (await env.client.get(url)).status_code == 404


def test_ics_folds_long_lines() -> None:
    line = "SUMMARY:" + "ә" * 100
    folded = calendar_feed._fold(line)
    assert all(len(part.encode()) <= 75 for part in folded.split("\r\n"))
    assert folded.replace("\r\n ", "") == line


@pytest.mark.db
class TestEmailNotifications:
    async def test_missed_goes_to_email_when_no_telegram(self, env: Env) -> None:
        fam = await new_family(env)
        await env.client.patch("/api/family", json={"email": "aigul@example.com", "demo_mode": True},
                               headers=fam["h"])
        task = await new_task(env, fam)
        await env.client.post(f"/api/tasks/{task['id']}/remind-now", headers=fam["h"])
        await tick(env)  # без почтового канала письмо ждёт в очереди
        env.clock.now += timedelta(minutes=2)
        app: Any = env.app
        await Scheduler(app.state.settings, app.state.db, None, env.clock, app.state.mailer).run_once()
        rows = await sql("SELECT kind, channel, status FROM notifications WHERE channel = 'email'")
        assert rows and rows[0][2] == "sent"
        to, subject, text = mailer(env).sent[-1]
        assert to == "aigul@example.com" and "/app" in text and "Umutpa" in subject

    async def test_sos_reports_zero_recipients(self, env: Env) -> None:
        fam = await new_family(env)  # ни Telegram, ни почты
        r = await env.client.post(f"/api/elder/{fam['elder_token']}/sos")
        assert r.status_code == 200 and r.json() == {"notified": 0}
        await env.client.patch("/api/family", json={"email": "sos2@example.com"}, headers=fam["h"])
        env.clock.advance(minutes=1)
        r = await env.client.post(f"/api/elder/{fam['elder_token']}/sos")
        assert r.json() == {"notified": 1}

    async def test_sos_reaches_email_only_relative(self, env: Env) -> None:
        fam = await new_family(env)
        await env.client.patch("/api/family", json={"email": "sos@example.com"}, headers=fam["h"])
        r = await env.client.post(f"/api/elder/{fam['elder_token']}/sos")
        assert r.status_code in (200, 204)
        rows = await sql("SELECT kind, channel FROM notifications WHERE kind = 'sos'")
        assert rows == [("sos", "email")]


@pytest.mark.db
class TestCardVideo:
    async def test_upload_replace_and_delete_video(self, env: Env) -> None:
        fam = await new_family(env)
        card = (await env.client.post("/api/cards", json={"name": "Дана"}, headers=fam["h"])).json()
        r = await env.client.post(f"/api/cards/{card['id']}/video", files={"video": ("v.mp4", MP4, "video/mp4")},
                                  headers=fam["h"])
        assert r.status_code == 200 and r.json()["video_url"]
        first = r.json()["video_url"]
        r = await env.client.post(f"/api/cards/{card['id']}/video", files={"video": ("v.mp4", MP4, "video/mp4")},
                                  headers=fam["h"])
        assert r.json()["video_url"] != first
        elder = (await env.client.get(f"/api/elder/{fam['elder_token']}/cards")).json()
        assert elder[0]["video_url"]
        r = await env.client.post(f"/api/cards/{card['id']}/video", files={"video": ("v.jpg", b"\xff\xd8\xff" + b"0" * 50,
                                                                                    "image/jpeg")}, headers=fam["h"])
        assert r.status_code == 415
        r = await env.client.delete(f"/api/cards/{card['id']}/video", headers=fam["h"])
        assert r.json()["video_url"] is None

    async def test_bot_video_note_asks_whose_card(self, env: Env) -> None:
        fam = await new_family(env)
        await webhook(env, msg(1, 81, text=f"/start {fam['code']}"))
        card = (await env.client.post("/api/cards", json={"name": "Дана"}, headers=fam["h"])).json()
        env.tg.files["vn"] = MP4
        await webhook(env, msg(3, 81, video_note={"file_id": "vn", "duration": 40}))
        assert "15" in env.tg.sent()[-1]["text"]
        await webhook(env, msg(4, 81, video_note={"file_id": "vn", "duration": 9}))
        ask = env.tg.sent()[-1]
        kb = ask["reply_markup"]["inline_keyboard"]
        assert kb[0][0]["callback_data"] == "v:me"  # «Это я» — первой кнопкой
        data = kb[1][0]["callback_data"]
        assert data == f"v:{card['id']}"
        await webhook(env, {"update_id": 5, "callback_query": {"id": "c5", "from": {"id": 81}, "data": data,
                                                               "message": {"message_id": 77, "chat": {"id": 81}}}})
        assert "Дана" in env.tg.sent("editMessageText")[-1]["text"]
        cards = (await env.client.get("/api/cards", headers=fam["h"])).json()
        assert cards[0]["video_url"]
        # повторное нажатие: кружок уже сохранён
        await webhook(env, {"update_id": 6, "callback_query": {"id": "c6", "from": {"id": 81}, "data": data,
                                                               "message": {"message_id": 77, "chat": {"id": 81}}}})
        assert env.tg.sent("answerCallbackQuery")[-1].get("text")

    async def test_bot_video_note_this_is_me_creates_own_card(self, env: Env) -> None:
        fam = await new_family(env)
        await webhook(env, msg(1, 83, text=f"/start {fam['code']}"))
        env.tg.files["vm"] = MP4
        await webhook(env, msg(2, 83, video_note={"file_id": "vm", "duration": 7}))
        await webhook(env, {"update_id": 3, "callback_query": {"id": "c3", "from": {"id": 83}, "data": "v:me",
                                                               "message": {"message_id": 70, "chat": {"id": 83}}}})
        cards = (await env.client.get("/api/cards", headers=fam["h"])).json()
        assert len(cards) == 1 and cards[0]["video_url"] and cards[0]["relative_id"] is not None

    async def test_my_card_created_once_and_claims_same_name(self, env: Env) -> None:
        fam = await new_family(env)
        me = (await env.client.get("/api/family", headers=fam["h"])).json()["me"]
        # карточку с моим именем уже завёл кто-то из семьи — она становится моей
        made = (await env.client.post("/api/cards", json={"name": me["name"]}, headers=fam["h"])).json()
        r = await env.client.post("/api/cards/me", headers=fam["h"])
        assert r.status_code == 200 and r.json()["id"] == made["id"] and r.json()["relative_id"] == me["id"]
        again = (await env.client.post("/api/cards/me", headers=fam["h"])).json()
        assert again["id"] == made["id"]
        assert len((await env.client.get("/api/cards", headers=fam["h"])).json()) == 1

    async def test_my_card_new_with_phrase(self, env: Env) -> None:
        fam = await new_family(env)
        await env.client.post("/api/cards", json={"name": "Другой"}, headers=fam["h"])
        r = (await env.client.post("/api/cards/me", headers=fam["h"])).json()
        assert r["relative_id"] and r["phrase"] and r["name"] != "Другой"
        elder = (await env.client.get(f"/api/elder/{fam['elder_token']}/cards")).json()
        assert len(elder) == 2

    async def test_bot_video_with_caption_goes_straight_to_card(self, env: Env) -> None:
        fam = await new_family(env)
        await webhook(env, msg(1, 82, text=f"/start {fam['code']}"))
        await env.client.post("/api/cards", json={"name": "Ерлан"}, headers=fam["h"])
        env.tg.files["v2"] = MP4
        await webhook(env, msg(2, 82, video={"file_id": "v2", "duration": 5}, caption="ерлан"))
        assert "Ерлан" in env.tg.sent()[-1]["text"]
        cards = (await env.client.get("/api/cards", headers=fam["h"])).json()
        assert cards[0]["video_url"]


@pytest.mark.db
class TestElderEmail:
    async def test_calendar_letter_and_reminder_letters(self, env: Env) -> None:
        fam = await new_family(env)
        await new_task(env, fam, time="09:00")
        r = await env.client.patch("/api/family", json={"elder_email": "Saule@Example.com"}, headers=fam["h"])
        assert r.json()["elder_email"] == "saule@example.com"
        app: Any = env.app
        sch = Scheduler(app.state.settings, app.state.db, None, env.clock, app.state.mailer)
        await sch.run_once()
        i = next(k for k, x in enumerate(mailer(env).sent) if "webcal:" in x[2])
        to, subject, text = mailer(env).sent[i]
        assert to == "saule@example.com" and "Сәуле апа" in subject and "calendar.google.com" in text
        name, ics = mailer(env).attachments[i][0]
        assert name == "umutpa.ics" and b"BEGIN:VCALENDAR" in ics
        # в момент дела — письмо с фразой и ссылкой на экран, один раз
        task = await new_task(env, fam, type="task", icon="walk", title="Серуен", time="18:00", urgent=False)
        await env.client.post(f"/api/tasks/{task['id']}/remind-now", headers=fam["h"])
        await sch.run_once()
        await sch.run_once()
        letters = [x for x in mailer(env).sent if x[1].startswith("⏰") and "Серуен" in x[1]]
        assert len(letters) == 1 and "Серуен" in letters[0][1] and f"/e/{fam['elder_token']}" in letters[0][2]
        # та же почта ещё раз — письмо с расписанием не повторяется; пустая — убрать
        before = len(mailer(env).sent)
        await env.client.patch("/api/family", json={"elder_email": "saule@example.com"}, headers=fam["h"])
        await sch.run_once()
        assert len([x for x in mailer(env).sent[before:] if "webcal:" in x[2]]) == 0
        r = await env.client.patch("/api/family", json={"elder_email": ""}, headers=fam["h"])
        assert r.json()["elder_email"] is None

    async def test_resend_mailer_sends_attachments(self) -> None:
        import base64

        import httpx

        bodies: list[Any] = []

        def handler(req: httpx.Request) -> httpx.Response:
            import json as _json

            bodies.append(_json.loads(req.content))
            return httpx.Response(200, json={})

        m = ResendMailer("re_test", "U <a@b.kz>", transport=httpx.MockTransport(handler))
        await m.send("x@b.kz", "S", "T", [("a.ics", b"ICS")])
        assert bodies[0]["attachments"] == [{"filename": "a.ics", "content": base64.b64encode(b"ICS").decode()}]
        await m.aclose()


@pytest.mark.db
class TestMemories:
    async def test_add_list_patch_delete_and_elder_sees(self, env: Env) -> None:
        fam = await new_family(env)
        r = await env.client.post("/api/memories", json={"album": "Жұмыс", "title": "Мұғалім",
                                                         "text": "Шымкентте 30 жыл мұғалім болды", "year": 1975},
                                  headers=fam["h"])
        assert r.status_code == 200, r.text
        x = r.json()
        assert x["album"] == "Жұмыс" and x["author"] == "Айгүл" and x["year"] == 1975
        r = await env.client.post("/api/memories", json={"album": "Жұмыс"}, headers=fam["h"])
        assert r.status_code == 422  # ни фото, ни текста
        r = await env.client.patch(f"/api/memories/{x['id']}", json={"text": "Шымкентте мұғалім"}, headers=fam["h"])
        assert r.json()["text"] == "Шымкентте мұғалім"
        elder = (await env.client.get(f"/api/elder/{fam['elder_token']}/memories")).json()
        assert [e["title"] for e in elder] == ["Мұғалім"]
        exported = (await env.client.get("/api/family/export", headers=fam["h"])).json()
        assert exported["memories"][0]["title"] == "Мұғалім"
        r = await env.client.delete(f"/api/memories/{x['id']}", headers=fam["h"])
        assert r.status_code == 204
        assert (await env.client.get("/api/memories", headers=fam["h"])).json() == []
        assert (await env.client.delete(f"/api/memories/{x['id']}", headers=fam["h"])).status_code == 404

    async def test_other_family_cannot_touch(self, env: Env) -> None:
        a = await new_family(env)
        b = await new_family(env, "Басқа апа")
        x = (await env.client.post("/api/memories", json={"text": "Құпия"}, headers=a["h"])).json()
        assert (await env.client.get("/api/memories", headers=b["h"])).json() == []
        r = await env.client.patch(f"/api/memories/{x['id']}", json={"text": "x"}, headers=b["h"])
        assert r.status_code == 404
        assert (await env.client.get(f"/api/elder/{b['elder_token']}/memories")).json() == []


@pytest.mark.db
class TestGeo:
    HOME = (43.238949, 76.889709)  # Алматы

    async def test_off_by_default_and_zone_alerts(self, env: Env) -> None:
        fam = await new_family(env)
        await env.client.patch("/api/family", json={"email": "geo@example.com"}, headers=fam["h"])
        tok = fam["elder_token"]
        lat, lng = self.HOME
        r = await env.client.post(f"/api/elder/{tok}/location", json={"lat": lat, "lng": lng, "accuracy": 20})
        assert r.json() == {"enabled": False, "inside": None}  # без согласия семьи ничего не храним
        assert (await env.client.get(f"/api/elder/{tok}/poll")).json()["geo"] is False
        r = await env.client.patch("/api/geo", json={"enabled": True, "home_lat": lat, "home_lng": lng, "radius": 200},
                                   headers=fam["h"])
        assert r.json()["enabled"] and r.json()["home"]["radius"] == 200
        assert (await env.client.get(f"/api/elder/{tok}/poll")).json()["geo"] is True
        r = await env.client.post(f"/api/elder/{tok}/location", json={"lat": lat, "lng": lng, "accuracy": 20})
        assert r.json() == {"enabled": True, "inside": True}
        env.clock.advance(minutes=1)
        far = {"lat": lat + 0.01, "lng": lng, "accuracy": 15}  # ~1,1 км на север
        r = await env.client.post(f"/api/elder/{tok}/location", json=far)
        assert r.json()["inside"] is False
        env.clock.advance(minutes=1)
        await env.client.post(f"/api/elder/{tok}/location", json=far)  # повтор вне зоны — без второго сообщения
        rows = await sql("SELECT kind FROM notifications WHERE kind LIKE 'geo%'")
        assert [r.kind for r in rows] == ["geo_out"]
        env.clock.advance(minutes=1)
        await env.client.post(f"/api/elder/{tok}/location", json={"lat": lat, "lng": lng, "accuracy": 10})
        rows = await sql("SELECT kind FROM notifications WHERE kind LIKE 'geo%' ORDER BY id")
        assert [r.kind for r in rows] == ["geo_out", "geo_back"]
        g = (await env.client.get("/api/geo", headers=fam["h"])).json()
        assert len(g["track"]) == 4 and g["inside"] is True and g["last"]["lat"] == pytest.approx(lat)
        (pt,) = (await sql("SELECT point FROM locations ORDER BY id LIMIT 1"))
        assert pt.point.startswith("gAAAA")  # координаты зашифрованы

    async def test_low_battery_once_and_isolation(self, env: Env) -> None:
        fam = await new_family(env)
        await env.client.patch("/api/family", json={"email": "bat@example.com"}, headers=fam["h"])
        await env.client.patch("/api/geo", json={"enabled": True}, headers=fam["h"])
        tok = fam["elder_token"]
        p = {"lat": 43.2, "lng": 76.9, "accuracy": 30}
        await env.client.post(f"/api/elder/{tok}/location", json={**p, "battery": 12, "charging": False})
        env.clock.advance(minutes=1)
        await env.client.post(f"/api/elder/{tok}/location", json={**p, "battery": 10, "charging": False})
        assert len(await sql("SELECT id FROM notifications WHERE kind = 'battery_low'")) == 1
        other = await new_family(env, "Басқа апа")
        g = (await env.client.get("/api/geo", headers=other["h"])).json()
        assert g["track"] == [] and g["enabled"] is False

    async def test_lost_alerts_family_and_shows_home(self, env: Env) -> None:
        fam = await new_family(env)
        await env.client.patch("/api/family", json={"email": "lost@example.com", "phone": "+77011234567"},
                               headers=fam["h"])
        tok = fam["elder_token"]
        lat, lng = self.HOME
        r = await env.client.patch("/api/geo", json={"enabled": True, "home_lat": lat, "home_lng": lng, "radius": 200,
                                                     "home_address": "  Абай даңғылы 10, пәтер 5 "}, headers=fam["h"])
        assert r.json()["home_address"] == "Абай даңғылы 10, пәтер 5"
        far = {"lat": lat + 0.01, "lng": lng, "accuracy": 15}
        await env.client.post(f"/api/elder/{tok}/location", json=far)
        assert (await env.client.get(f"/api/elder/{tok}/poll")).json()["outside"] is True
        env.clock.advance(minutes=1)
        r = await env.client.post(f"/api/elder/{tok}/lost", json={})  # точку берём последнюю известную
        body = r.json()
        assert r.status_code == 200 and body["notified"] == 1
        assert body["home_address"] == "Абай даңғылы 10, пәтер 5" and body["home"]["lat"] == pytest.approx(lat)
        assert body["calls"][0]["phone"] == "+77011234567"
        rows = await sql("SELECT kind FROM notifications WHERE kind = 'lost'")
        assert len(rows) == 1
        (addr,) = await sql("SELECT home_address FROM families WHERE home_address IS NOT NULL")
        assert addr.home_address.startswith("gAAAA")  # адрес зашифрован
        # карта выключена — точку не храним и не отправляем, но тревога всё равно уходит
        await env.client.patch("/api/geo", json={"enabled": False}, headers=fam["h"])
        env.clock.advance(minutes=1)
        n = len(await sql("SELECT id FROM locations"))
        r = await env.client.post(f"/api/elder/{tok}/lost", json={"lat": lat, "lng": lng})
        assert r.json()["notified"] == 1 and len(await sql("SELECT id FROM locations")) == n
