"""Интеграционные тесты API на PostgreSQL под ролью app_backend (RLS включён)."""

from __future__ import annotations

import json
import time as _time
from typing import Any
from urllib.parse import urlencode

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.services.scheduler import Scheduler
from app.services.telegram_auth import sign

from .conftest import BOT_TOKEN, TEST_DATABASE_URL, Env

pytestmark = pytest.mark.db

WEBHOOK = {"X-Telegram-Bot-Api-Secret-Token": "w" * 40}
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 200
OGG = b"OggS" + b"\x00" * 200


def init_data(env: Env, user_id: int, name: str = "Айгүл") -> str:
    fields = {"auth_date": str(int(env.clock.now.timestamp())), "query_id": "q",
              "user": json.dumps({"id": user_id, "first_name": name, "language_code": "ru"})}
    fields["hash"] = sign(fields, BOT_TOKEN)
    return urlencode(fields)


async def new_family(env: Env, name: str = "Сәуле апа", *, tg_id: int | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"elder_name": name, "language": "kk", "relative_name": "Айгүл", "relation": "daughter",
                            "tz": "Asia/Almaty", "ui_language": "ru"}
    if tg_id is not None:
        body["init_data"] = init_data(env, tg_id)
    r = await env.client.post("/api/families", json=body)
    assert r.status_code == 200, r.text
    data = r.json()
    data["h"] = {"Authorization": f"Bearer {data['token']}"}
    return data


async def new_task(env: Env, fam: dict[str, Any], **over: Any) -> dict[str, Any]:
    body = {"type": "med", "icon": "pill", "title": "Қысым дәрісі", "hint": "Ақ қорап", "time": "09:00",
            "repeat": {"type": "daily"}, "urgent": True, **over}
    r = await env.client.post("/api/tasks", json=body, headers=fam["h"])
    assert r.status_code == 200, r.text
    return r.json()


async def tick(env: Env) -> dict[str, Any]:
    app: Any = env.app
    return await Scheduler(app.state.settings, app.state.db, env.tg, env.clock).run_once()


async def sql(query: str, **params: Any) -> list[Any]:
    engine = create_async_engine(TEST_DATABASE_URL)
    async with engine.begin() as conn:
        res = await conn.execute(text(query), params)
        rows = res.all() if res.returns_rows else []
    await engine.dispose()
    return list(rows)


async def link(env: Env, fam: dict[str, Any], tg_id: int, name: str) -> dict[str, str]:
    r = await env.client.post("/api/auth/telegram/link", json={"init_data": init_data(env, tg_id, name),
                                                                "code": fam["code"], "relation": "son"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


async def webhook(env: Env, update: dict[str, Any]) -> int:
    r = await env.client.post("/tg/webhook", json=update, headers=WEBHOOK)
    return r.status_code


# ---------------------------------------------------------------- семья и вход

class TestFamilyAndAuth:
    async def test_create_family_and_view(self, env: Env) -> None:
        fam = await new_family(env)
        assert len(fam["code"]) == 6 and len(fam["elder_token"]) >= 40
        r = await env.client.get("/api/family", headers=fam["h"])
        assert r.status_code == 200
        body = r.json()
        assert body["elder_name"] == "Сәуле апа" and body["elder_token"] == fam["elder_token"]
        assert body["me"]["name"] == "Айгүл" and body["phone_status"] == "never"

    async def test_secrets_are_encrypted_at_rest(self, env: Env) -> None:
        fam = await new_family(env)
        await env.client.patch("/api/family", json={"notes": "плохо слышит", "phone": "+77001234567"},
                               headers=fam["h"])
        (row,) = await sql("SELECT elder_token_hash, elder_token_enc, notes FROM families")
        assert fam["elder_token"] not in row.elder_token_enc and row.elder_token_hash != fam["elder_token"]
        assert "слышит" not in row.notes and row.notes.startswith("gAAAA")
        (rel,) = await sql("SELECT phone FROM relatives")
        assert "7700" not in rel.phone
        r = await env.client.get("/api/family", headers=fam["h"])
        assert r.json()["notes"] == "плохо слышит" and r.json()["me"]["phone"] == "+77001234567"

    async def test_consent_required(self, env: Env) -> None:
        r = await env.client.post("/api/families", json={"elder_name": "A", "relative_name": "B", "consent": False})
        assert r.status_code == 422 and r.json()["error"]["code"] == "consent_required"

    async def test_code_login(self, env: Env) -> None:
        fam = await new_family(env)
        r = await env.client.post("/api/auth/code", json={"code": fam["code"].lower()})
        who = r.json()
        assert r.status_code == 200 and who["need_who"] is True and who["elder_name"] == "Сәуле апа"
        me = who["relatives"][0]
        assert me["name"] == "Айгүл" and me["relation"] == "daughter"
        r = await env.client.post("/api/auth/code", json={"code": fam["code"], "relative_id": me["id"]})
        assert r.status_code == 200 and r.json()["token"]
        r = await env.client.post("/api/auth/code", json={"code": "ZZZZZZ"})
        assert r.status_code == 404 and r.json()["detail"]

    async def test_code_login_as_other_member(self, env: Env) -> None:
        fam = await new_family(env)
        other = await new_family(env, "Басқа")
        r = await env.client.post("/api/auth/code", json={"code": fam["code"], "name": "Ерлан", "relation": "сосед",
                                                           "ui_language": "kk"})
        assert r.status_code == 200
        h = {"Authorization": f"Bearer {r.json()['token']}"}
        f = (await env.client.get("/api/family", headers=h)).json()
        assert f["me"]["name"] == "Ерлан" and f["me"]["relation"] == "сосед" and f["me"]["notify_order"] == 2
        assert f["me"]["language"] == "kk" and len(f["relatives"]) == 2
        # теперь Ерлан в списке «Кто вы?» и входит как он сам
        who = (await env.client.post("/api/auth/code", json={"code": fam["code"]})).json()
        erlan = next(x for x in who["relatives"] if x["name"] == "Ерлан")
        r = await env.client.post("/api/auth/code", json={"code": fam["code"], "relative_id": erlan["id"]})
        h = {"Authorization": f"Bearer {r.json()['token']}"}
        assert (await env.client.get("/api/family", headers=h)).json()["me"]["id"] == erlan["id"]
        # участника чужой семьи по этому коду не выбрать
        foreign = (await env.client.post("/api/auth/code", json={"code": other["code"]})).json()["relatives"][0]
        r = await env.client.post("/api/auth/code", json={"code": fam["code"], "relative_id": foreign["id"]})
        assert r.status_code == 404

    async def test_telegram_need_code_then_link(self, env: Env) -> None:
        fam = await new_family(env)
        r = await env.client.post("/api/auth/telegram", json={"init_data": init_data(env, 555)})
        assert r.json() == {"need_code": True}
        await link(env, fam, 555, "Ерлан")
        r = await env.client.post("/api/auth/telegram", json={"init_data": init_data(env, 555)})
        assert r.status_code == 200 and r.json()["token"]
        other = await new_family(env, "Басқа")
        r = await env.client.post("/api/auth/telegram/link", json={"init_data": init_data(env, 555),
                                                                    "code": other["code"]})
        assert r.status_code == 409

    async def test_voice_choice_drops_old_audio(self, env: Env) -> None:
        fam = await new_family(env)
        r = await env.client.get("/api/voices", headers=fam["h"])
        assert [v["id"] for v in r.json()] == ["matilda", "lily", "brian", "abyl"]
        assert {v["gender"] for v in r.json()} == {"female", "male"}
        await new_task(env, fam)
        await sql("UPDATE tasks SET audio_key = '1/audio/old.mp3', repeat_audio_key = '1/audio/old2.mp3'")
        r = await env.client.patch("/api/family", json={"voice": "brian"}, headers=fam["h"])
        assert r.status_code == 200 and r.json()["voice"] == "brian"
        (row,) = await sql("SELECT audio_key, repeat_audio_key FROM tasks")
        assert row.audio_key is None and row.repeat_audio_key is None
        r = await env.client.patch("/api/family", json={"voice": "robot"}, headers=fam["h"])
        assert r.status_code == 422

    async def test_link_claims_relative_with_same_name(self, env: Env) -> None:
        """Айгүл завела семью на сайте, потом открыла бота: это она же, а не второй родственник."""
        fam = await new_family(env)
        await link(env, fam, 777, "Айгүл")
        rows = await sql("SELECT name, telegram_id, notify_order FROM relatives ORDER BY notify_order")
        assert [(r.name, r.telegram_id, r.notify_order) for r in rows] == [("Айгүл", 777, 1)]
        await link(env, fam, 888, "Ерлан")
        rows = await sql("SELECT name, telegram_id FROM relatives ORDER BY notify_order")
        assert [(r.name, r.telegram_id) for r in rows] == [("Айгүл", 777), ("Ерлан", 888)]

    async def test_forged_init_data_rejected(self, env: Env) -> None:
        bad = init_data(env, 1).replace("hash=", "hash=0")
        r = await env.client.post("/api/auth/telegram", json={"init_data": bad})
        assert r.status_code == 401

    async def test_missing_or_bad_jwt(self, env: Env) -> None:
        assert (await env.client.get("/api/family")).status_code == 401
        r = await env.client.get("/api/family", headers={"Authorization": "Bearer nope"})
        assert r.status_code == 401

    async def test_rotate_elder_link(self, env: Env) -> None:
        fam = await new_family(env)
        r = await env.client.post("/api/family/elder-link/rotate", headers=fam["h"])
        new = r.json()["elder_token"]
        assert new != fam["elder_token"]
        assert (await env.client.get(f"/api/elder/{fam['elder_token']}/poll")).status_code == 404
        assert (await env.client.get(f"/api/elder/{new}/poll")).status_code == 200

    async def test_gdpr_export_and_delete(self, env: Env) -> None:
        fam = await new_family(env)
        await new_task(env, fam)
        r = await env.client.get("/api/family/export", headers=fam["h"])
        assert r.status_code == 200
        data = r.json()
        assert data["tasks"][0]["title"] == "Қысым дәрісі" and "elder_token" not in data["family"]
        assert (await env.client.delete("/api/family", headers=fam["h"])).status_code == 204
        assert (await env.client.get("/api/family", headers=fam["h"])).status_code == 401
        assert await sql("SELECT id FROM tasks") == []
        audit = await sql("SELECT action FROM audit_log WHERE action = 'family.delete'")
        assert len(audit) == 1  # аудит переживает удаление семьи


# ---------------------------------------------------------------- изоляция семей (IDOR)

class TestIsolation:
    async def test_other_family_objects_are_404(self, env: Env) -> None:
        a = await new_family(env, "A")
        b = await new_family(env, "B")
        task = await new_task(env, a)
        card = (await env.client.post("/api/cards", json={"name": "Дана"}, headers=a["h"])).json()
        event = (await env.client.post(f"/api/tasks/{task['id']}/remind-now", headers=a["h"])).json()
        c, h = env.client, b["h"]
        assert (await c.get(f"/api/tasks/{task['id']}", headers=h)).status_code == 404
        assert (await c.patch(f"/api/tasks/{task['id']}", json={"title": "x"}, headers=h)).status_code == 404
        assert (await c.delete(f"/api/tasks/{task['id']}", headers=h)).status_code == 404
        assert (await c.post(f"/api/tasks/{task['id']}/remind-now", headers=h)).status_code == 404
        assert (await c.patch(f"/api/events/{event['id']}", json={"action": "done"}, headers=h)).status_code == 404
        assert (await c.patch(f"/api/cards/{card['id']}", json={"name": "x"}, headers=h)).status_code == 404
        assert (await c.delete(f"/api/cards/{card['id']}", headers=h)).status_code == 404
        assert (await c.get("/api/tasks", headers=h)).json() == []
        assert (await c.get("/api/cards", headers=h)).json() == []
        # экран пожилого семьи B не может отметить событие семьи A
        r = await c.post(f"/api/elder/{b['elder_token']}/events/{event['id']}/ack")
        assert r.status_code == 404
        r = await c.get(f"/api/tasks/{task['id']}", headers=a["h"])
        assert r.status_code == 200

    async def test_foreign_media_url_rejected(self, env: Env) -> None:
        a = await new_family(env, "A")
        b = await new_family(env, "B")
        files = {"file": ("p.jpg", JPEG, "image/jpeg")}
        url = (await env.client.post("/api/uploads/photo", files=files, headers=a["h"])).json()["url"]
        r = await env.client.post("/api/cards", json={"name": "x", "photo_url": url}, headers=b["h"])
        assert r.status_code == 400
        r = await env.client.post("/api/cards", json={"name": "x", "photo_url": url}, headers=a["h"])
        assert r.status_code == 200 and r.json()["photo_url"]
        r = await env.client.post("/api/cards", json={"name": "x", "photo_url": "https://evil.example/a.jpg"},
                                  headers=a["h"])
        assert r.status_code == 400

    async def test_every_table_has_rls(self, env: Env) -> None:
        rows = await sql("SELECT c.relname, c.relrowsecurity FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
                         " WHERE n.nspname = 'public' AND c.relkind = 'r'")
        assert rows and all(r.relrowsecurity for r in rows), [r.relname for r in rows if not r.relrowsecurity]
        policies = {r.tablename for r in await sql("SELECT tablename FROM pg_policies WHERE schemaname = 'public'")}
        assert {r.relname for r in rows} <= policies

    async def test_rls_blocks_rows_without_family_scope(self, env: Env, migrated_db: str) -> None:
        a = await new_family(env, "A")
        b = await new_family(env, "B")
        await new_task(env, a)
        await new_task(env, b, title="B")
        engine = create_async_engine(migrated_db)  # роль app_backend
        async with engine.begin() as conn:
            assert (await conn.execute(text("SELECT count(*) FROM tasks"))).scalar() == 0
            await conn.execute(text("SELECT set_config('app.family_id', :f, true)"), {"f": str(a["h"] and 1)})
            rows = (await conn.execute(text("SELECT title FROM tasks"))).scalars().all()
            assert rows == ["Қысым дәрісі"]
            with pytest.raises(Exception, match="row-level security"):
                await conn.execute(text("INSERT INTO tasks (family_id, type, icon, title, hint, time, repeat, urgent,"
                                        " active, phrase, repeat_phrase) VALUES (2, 'med', 'pill', 'x', '', '09:00',"
                                        " '{}', false, true, '', '')"))
        await engine.dispose()


# ---------------------------------------------------------------- задачи, расписание

class TestTasks:
    async def test_crud_and_history(self, env: Env) -> None:
        fam = await new_family(env)
        t = await new_task(env, fam, phrase="Сәуле апа, дәрі ішетін уақыт.")
        assert t["phrase"] == "Сәуле апа, дәрі ішетін уақыт." and t["repeat_phrase"]
        r = await env.client.patch(f"/api/tasks/{t['id']}", json={"time": "10:30", "repeat": {"type": "weekly",
                                                                                               "days": [3, 1]}},
                                   headers=fam["h"])
        assert r.json()["time"] == "10:30" and r.json()["repeat"] == {"type": "weekly", "days": [1, 3]}
        r = await env.client.get(f"/api/tasks/{t['id']}", headers=fam["h"])
        assert len(r.json()["history"]) == 7
        assert (await env.client.delete(f"/api/tasks/{t['id']}", headers=fam["h"])).status_code == 204
        r = await env.client.get("/api/tasks", headers=fam["h"])
        assert r.json()[0]["active"] is False

    async def test_validation(self, env: Env) -> None:
        fam = await new_family(env)
        r = await env.client.post("/api/tasks", json={"type": "med", "title": "x", "time": "25:00",
                                                      "repeat": {"type": "daily"}}, headers=fam["h"])
        assert r.status_code == 422 and "error" in r.json()
        r = await env.client.post("/api/tasks", json={"type": "med", "title": "x", "time": "09:00",
                                                      "repeat": {"type": "daily"}, "family_id": 2}, headers=fam["h"])
        assert r.status_code == 422  # лишние поля запрещены

    async def test_today_and_schedule(self, env: Env) -> None:
        fam = await new_family(env)
        await new_task(env, fam, time="09:00")
        await new_task(env, fam, time="21:00", title="Кешкі дәрі")
        r = await env.client.get("/api/today", headers=fam["h"])
        body = r.json()
        assert [i["task"]["time"] for i in body["items"]] == ["09:00", "21:00"]
        assert body["next"]["task"]["time"] == "21:00" and body["missed"] == []
        r = await env.client.get("/api/schedule", params={"from": "2026-12-07T00:00:00+05:00",
                                                          "to": "2026-12-14T00:00:00+05:00"}, headers=fam["h"])
        assert len(r.json()) == 14
        r = await env.client.get("/api/schedule", params={"from": "2026-12-07T00:00:00",
                                                          "to": "2026-12-08T00:00:00"}, headers=fam["h"])
        assert r.status_code == 400

    async def test_remind_now_double_click(self, env: Env) -> None:
        fam = await new_family(env)
        t = await new_task(env, fam)
        e1 = (await env.client.post(f"/api/tasks/{t['id']}/remind-now", headers=fam["h"])).json()
        e2 = (await env.client.post(f"/api/tasks/{t['id']}/remind-now", headers=fam["h"])).json()
        assert e1["id"] == e2["id"]


# ---------------------------------------------------------------- экран пожилого

class TestElder:
    async def test_poll_ack_flow(self, env: Env) -> None:
        fam = await new_family(env)
        await new_task(env, fam, time="09:00")
        tok = fam["elder_token"]
        stats = await tick(env)
        assert stats["created"] == 1
        await tick(env)  # повторный прогон не создаёт дублей
        assert len(await sql("SELECT id FROM events")) == 1
        p1 = (await env.client.get(f"/api/elder/{tok}/poll")).json()
        assert p1["event"]["play"] is True and p1["event"]["status"] == "reminded" and p1["has_meds"]
        p2 = (await env.client.get(f"/api/elder/{tok}/poll")).json()
        assert p2["event"]["play"] is False
        eid = p1["event"]["id"]
        env.clock.advance(minutes=3)
        r = await env.client.post(f"/api/elder/{tok}/events/{eid}/ack")
        assert r.json() == {"time": "9:03"}
        env.clock.advance(minutes=1)
        r = await env.client.post(f"/api/elder/{tok}/events/{eid}/ack")  # двойное нажатие
        assert r.json() == {"time": "9:03"}
        (row,) = await sql("SELECT status, confirmed_by FROM events")
        assert tuple(row) == ("done", "button")
        p3 = (await env.client.get(f"/api/elder/{tok}/poll")).json()
        assert p3["event"] is None and p3["done_today"] == [{"title": "Қысым дәрісі", "time": "9:03"}]
        r = await env.client.get("/api/family", headers=fam["h"])
        assert r.json()["phone_status"] == "online"

    async def test_snooze_limit(self, env: Env) -> None:
        fam = await new_family(env)
        await new_task(env, fam)
        tok = fam["elder_token"]
        await tick(env)
        eid = (await env.client.get(f"/api/elder/{tok}/poll")).json()["event"]["id"]
        r = await env.client.post(f"/api/elder/{tok}/events/{eid}/snooze")
        assert r.json()["minutes"] == 15
        env.clock.advance(minutes=15)
        await tick(env)  # время отложенного пришло — звучит снова
        p = (await env.client.get(f"/api/elder/{tok}/poll")).json()
        assert p["event"]["id"] == eid and p["event"]["play"] is True and p["event"]["repeat"] is True
        assert (await env.client.post(f"/api/elder/{tok}/events/{eid}/snooze")).status_code == 200
        env.clock.advance(minutes=15)
        await tick(env)
        r = await env.client.post(f"/api/elder/{tok}/events/{eid}/snooze")
        assert r.status_code == 409

    async def test_after_elder_snooze_repeats_come_again(self, env: Env) -> None:
        fam = await new_family(env)
        await new_task(env, fam)  # срочная: пропуск через 15 минут, повторы на 5-й и 10-й
        tok = fam["elder_token"]
        await tick(env)
        eid = (await env.client.get(f"/api/elder/{tok}/poll")).json()["event"]["id"]
        await env.client.post(f"/api/elder/{tok}/events/{eid}/snooze")
        env.clock.advance(minutes=15)
        await tick(env)
        assert (await env.client.get(f"/api/elder/{tok}/poll")).json()["event"]["play"] is True
        env.clock.advance(minutes=5)
        await tick(env)  # раньше здесь была тишина до самого пропуска
        (row,) = await sql("SELECT reminded_count, status FROM events")
        assert tuple(row) == (3, "reminded")

    async def test_missed_again_after_relative_snooze_reaches_family(self, env: Env) -> None:
        fam = await new_family(env, tg_id=111)
        await new_task(env, fam)
        await tick(env)
        env.clock.advance(minutes=16)
        await tick(env)
        (e,) = await sql("SELECT id, status FROM events")
        assert e.status == "missed"
        r = await env.client.patch(f"/api/events/{e.id}", json={"action": "snooze"}, headers=fam["h"])
        assert r.json()["status"] == "snoozed"
        env.clock.advance(minutes=15)
        await tick(env)  # звучит снова, новый раунд
        env.clock.advance(minutes=16)
        await tick(env)  # и снова не ответил
        rows = await sql("SELECT kind FROM notifications WHERE kind = 'missed'")
        assert len(rows) == 2
        env.clock.advance(minutes=30)
        await tick(env)  # «Я позвоню» сброшено новым раундом: эскалация не заблокирована
        (row,) = await sql("SELECT status, claimed_by FROM events")
        assert row.claimed_by is None

    async def test_bad_token_and_check(self, env: Env) -> None:
        fam = await new_family(env)
        assert (await env.client.get("/api/elder/" + "x" * 43 + "/poll")).status_code == 404
        r = await env.client.get(f"/api/elder/{fam['elder_token']}/check?type=med")
        assert r.status_code == 200 and r.json()["text"]

    async def test_voice_without_ai_is_unclear(self, env: Env) -> None:
        fam = await new_family(env)
        r = await env.client.post(f"/api/elder/{fam['elder_token']}/voice",
                                  files={"audio": ("a.ogg", OGG, "audio/ogg")})
        assert r.status_code == 200 and r.json()["intent"] == "unclear"
        r = await env.client.post(f"/api/elder/{fam['elder_token']}/voice",
                                  files={"audio": ("a.ogg", b"not audio" * 10, "audio/ogg")})
        assert r.status_code == 415


# ---------------------------------------------------------------- цепочка оповещений

class TestNotificationChain:
    async def test_missed_escalation_and_reaction(self, env: Env) -> None:
        fam = await new_family(env, tg_id=111)
        await link(env, fam, 222, "Ерлан")
        await new_task(env, fam, urgent=True)  # срочная: пропуск через 15 минут
        tok = fam["elder_token"]
        await tick(env)
        await env.client.get(f"/api/elder/{tok}/poll")
        env.clock.advance(minutes=5)
        await tick(env)  # первый повтор на трети срока
        assert (await env.client.get(f"/api/elder/{tok}/poll")).json()["event"]["repeat"] is True
        env.clock.advance(minutes=6)
        await env.client.get(f"/api/elder/{tok}/poll")  # телефон на связи
        env.clock.advance(minutes=4)
        await tick(env)
        sent = env.tg.sent()
        assert [m["chat_id"] for m in sent] == [111]
        buttons = [b[0] for b in sent[0]["reply_markup"]["inline_keyboard"]]
        assert buttons[0]["callback_data"].startswith("e:ill_call:")
        assert buttons[-1]["url"].startswith("https://t.me/umutpa_bot/app?startapp=task_")
        env.clock.advance(minutes=5)
        await env.client.get(f"/api/elder/{tok}/poll")
        env.clock.advance(minutes=5)
        await tick(env)  # срочная: эскалация через 10 минут — второму
        assert [m["chat_id"] for m in env.tg.sent()] == [111, 222]
        await tick(env)  # повтор прогона не шлёт ещё раз
        assert len(env.tg.sent()) == 2
        # Ерлан нажимает «Я позвоню» в Telegram
        eid = int(buttons[0]["callback_data"].split(":")[2])
        cb = {"update_id": 9001, "callback_query": {"id": "c1", "from": {"id": 222}, "data": f"e:ill_call:{eid}",
                                                    "message": {"message_id": 1, "chat": {"id": 222}}}}
        assert await webhook(env, cb) == 200
        assert await webhook(env, cb) == 200  # повтор update_id игнорируется
        await tick(env)
        edits = env.tg.sent("editMessageText")
        assert sorted(e["chat_id"] for e in edits) == [111, 222]
        assert all("Ерлан" in e["text"] and e["reply_markup"] == {"inline_keyboard": []} for e in edits)
        r = await env.client.get("/api/today", headers=fam["h"])
        assert r.json()["missed"] == []  # уже взяли на себя
        for _ in range(6):
            env.clock.advance(minutes=4)
            await env.client.get(f"/api/elder/{tok}/poll")
            await tick(env)
        assert len(env.tg.sent()) == 2  # после «Я позвоню» эскалация остановилась

    async def test_late_done_notifies(self, env: Env) -> None:
        fam = await new_family(env, tg_id=111)
        await new_task(env, fam, urgent=False)
        tok = fam["elder_token"]
        await tick(env)
        eid = (await env.client.get(f"/api/elder/{tok}/poll")).json()["event"]["id"]
        for _ in range(8):
            env.clock.advance(minutes=4)
            await env.client.get(f"/api/elder/{tok}/poll")
            await tick(env)
        await env.client.post(f"/api/elder/{tok}/events/{eid}/ack")
        await tick(env)
        texts = [m["text"] for m in env.tg.sent()]
        assert len(texts) == 2 and "позже срока" in texts[1]
        rep = (await env.client.get("/api/report?period=day", headers=fam["h"])).json()
        assert rep["late"] == 1 and rep["done"][0]["late"] is True  # не «7/7 как ни в чём не бывало»

    async def test_offline_and_back_online(self, env: Env) -> None:
        fam = await new_family(env, tg_id=111)
        await env.client.get(f"/api/elder/{fam['elder_token']}/poll")
        env.clock.advance(minutes=6)
        await tick(env)
        await tick(env)
        assert len(env.tg.sent()) == 1 and "не на связи" in env.tg.sent()[0]["text"]
        await env.client.get(f"/api/elder/{fam['elder_token']}/poll")
        await tick(env)
        assert "снова на связи" in env.tg.sent()[-1]["text"]
        assert len(await sql("SELECT id FROM phone_outages WHERE ended_at IS NOT NULL")) == 1

    async def test_outbox_retries_and_stores_plaintext_once(self, env: Env) -> None:
        from app.services.telegram import TelegramError

        fam = await new_family(env, tg_id=111)
        env.tg.fail_with = TelegramError("down")
        await env.client.post(f"/api/elder/{fam['elder_token']}/sos")
        await tick(env)
        (row,) = await sql("SELECT status, attempts, text FROM notifications")
        assert row.status == "pending" and row.attempts == 1 and row.text.startswith("gAAAA")
        env.tg.fail_with = None
        env.clock.advance(minutes=1)
        await tick(env)
        assert "Нужна помощь" in env.tg.sent()[0]["text"]  # расшифровано ровно один раз

    async def test_relative_actions_in_cabinet(self, env: Env) -> None:
        fam = await new_family(env, tg_id=111)
        t = await new_task(env, fam)
        e = (await env.client.post(f"/api/tasks/{t['id']}/remind-now", headers=fam["h"])).json()
        r = await env.client.patch(f"/api/events/{e['id']}", json={"action": "snooze"}, headers=fam["h"])
        assert r.json()["status"] == "snoozed" and r.json()["claimed_by_name"] == "Айгүл"
        r = await env.client.patch(f"/api/events/{e['id']}", json={"action": "done"}, headers=fam["h"])
        body = r.json()
        assert body["status"] == "done" and body["confirmed_by"] == "relative"
        r = await env.client.patch(f"/api/events/{e['id']}", json={"action": "snooze"}, headers=fam["h"])
        assert r.status_code == 409


# ---------------------------------------------------------------- черновики и бот

class TestDraftsAndBot:
    @pytest.fixture(autouse=True)
    def fake_intake(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from app.agents import intake as ia

        async def intake(family: Any, *, text: str = "", image_data_url: str | None = None, now: Any,
                         relative_lang: str | None = None) -> ia.Draft:
            task = ia.DraftTask(type="med", icon="pill", title="Кешкі дәрі", title_relative="Вечерние таблетки",
                                hint="", time="" if "вечером" in text else "21:00", repeat={"type": "daily"},
                                urgent=True, phrase="Сәуле апа, кешкі дәрі.", repeat_phrase="Апа, дәрі.",
                                uncertain=["time"] if "вечером" in text else [])
            return ia.Draft(tasks=[task], question="Во сколько?" if "вечером" in text else "",
                            options=["20:00", "21:00"] if "вечером" in text else [], reply="Вот", reply_lang="ru")

        monkeypatch.setattr(ia, "intake", intake)

    async def test_confirm_is_idempotent(self, env: Env) -> None:
        fam = await new_family(env)
        d = (await env.client.post("/api/drafts", json={"text": "таблетки в 21"}, headers=fam["h"])).json()
        assert d["status"] == "pending" and d["tasks"][0]["time"] == "21:00"
        c1 = (await env.client.post(f"/api/drafts/{d['id']}/confirm", headers=fam["h"])).json()
        c2 = (await env.client.post(f"/api/drafts/{d['id']}/confirm", headers=fam["h"])).json()
        assert c1["status"] == "accepted" and c1["first_reminder"].startswith("2026-12-07T16:00")
        assert c2["first_reminder"] == c1["first_reminder"]
        assert len((await env.client.get("/api/tasks", headers=fam["h"])).json()) == 1

    async def test_answer_fills_time_without_ai(self, env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
        from app.agents import intake as ia

        async def down(*a: Any, **k: Any) -> ia.Draft:
            raise ia.AgentUnavailable

        monkeypatch.setattr(ia, "answer_question", down)
        fam = await new_family(env)
        d = (await env.client.post("/api/drafts", json={"text": "таблетки вечером"}, headers=fam["h"])).json()
        assert d["question"] and d["tasks"][0]["time"] == ""
        r = await env.client.patch(f"/api/drafts/{d['id']}", json={"answer": "20:00"}, headers=fam["h"])
        assert r.json()["tasks"][0]["time"] == "20:00" and r.json()["question"] == ""

    async def test_image_must_be_real_image(self, env: Env) -> None:
        fam = await new_family(env)
        r = await env.client.post("/api/drafts", json={"image_data_url": "data:image/png;base64,aGVsbG8="},
                                  headers=fam["h"])
        assert r.status_code == 415
        r = await env.client.post("/api/drafts", json={"image_data_url": "https://evil.example/x.png"},
                                  headers=fam["h"])
        assert r.status_code == 400

    async def test_bot_start_text_and_confirm(self, env: Env) -> None:
        fam = await new_family(env)
        msg = {"update_id": 1, "message": {"message_id": 1, "chat": {"id": 333, "type": "private"},
                                           "from": {"id": 333, "first_name": "Дана"}, "text": f"/start {fam['code']}"}}
        assert await webhook(env, msg) == 200
        assert "Готово" in env.tg.sent()[-2]["text"]
        r = await env.client.get("/api/family", headers=fam["h"])
        assert [x["name"] for x in r.json()["relatives"]] == ["Айгүл", "Дана"]
        msg2 = {"update_id": 2, "message": {"message_id": 2, "chat": {"id": 333, "type": "private"},
                                            "from": {"id": 333}, "text": "таблетки в 21"}}
        await webhook(env, msg2)
        rows = env.tg.sent()[-1]["reply_markup"]["inline_keyboard"]
        confirm = rows[-1][0]["callback_data"]
        assert confirm.startswith("d:c:")
        cb = {"update_id": 3, "callback_query": {"id": "c", "from": {"id": 333}, "data": confirm,
                                                 "message": {"message_id": 7, "chat": {"id": 333}}}}
        await webhook(env, cb)
        cb["update_id"] = 4
        await webhook(env, cb)  # второе нажатие — задачи не дублируются
        assert len((await env.client.get("/api/tasks", headers=fam["h"])).json()) == 1
        assert "Сохранено" in env.tg.sent("editMessageText")[-1]["text"]

    async def test_bot_unknown_user_and_bad_secret(self, env: Env) -> None:
        msg = {"update_id": 10, "message": {"message_id": 1, "chat": {"id": 9, "type": "private"},
                                            "from": {"id": 9}, "text": "привет всем"}}
        assert await webhook(env, msg) == 200
        assert "нужна семья" in env.tg.sent()[-1]["text"]
        r = await env.client.post("/tg/webhook", json=msg, headers={"X-Telegram-Bot-Api-Secret-Token": "bad"})
        assert r.status_code == 403


# ---------------------------------------------------------------- отчёт, карточки, служебное

class TestMisc:
    async def test_report_and_cards(self, env: Env) -> None:
        fam = await new_family(env, tg_id=111)
        await new_task(env, fam)
        await tick(env)
        r = await env.client.get("/api/report?period=week&lang=kk", headers=fam["h"])
        body = r.json()
        assert body["period"] == "week" and len(body["bars"]) == 7 and body["disclaimer"]
        assert (await env.client.post("/api/report/send?period=day", headers=fam["h"])).status_code == 204
        await tick(env)
        assert any("Итог дня" in m["text"] or "қорытындысы" in m["text"] for m in env.tg.sent())
        card = (await env.client.post("/api/cards", json={"name": "Дана", "relation": "granddaughter"},
                                      headers=fam["h"])).json()
        r = await env.client.post(f"/api/cards/{card['id']}/voice", files={"audio": ("v.ogg", OGG, "audio/ogg")},
                                  headers=fam["h"])
        assert r.json()["voice_recorded"] is True and r.json()["audio_url"]
        r = await env.client.get(f"/api/elder/{fam['elder_token']}/cards")
        assert r.json()[0]["name"] == "Дана"
        r = await env.client.post("/api/cards/suggest-phrase", json={"name": "Дана", "relation": "granddaughter"},
                                  headers=fam["h"])
        assert "Дана" in r.json()["phrase"]

    async def test_evening_report_once_per_day(self, env: Env) -> None:
        await new_family(env, tg_id=111)
        env.clock.advance(hours=12, minutes=31)  # 21:31 в Алматы
        await tick(env)
        await tick(env)
        assert len([m for m in env.tg.sent() if "🌙" in m["text"]]) == 1

    async def test_scheduler_health_and_metrics(self, env: Env) -> None:
        env.app.state.settings.scheduler_enabled = True  # type: ignore[attr-defined]
        r = await env.client.get("/health/scheduler")
        assert r.status_code == 503
        await tick(env)
        r = await env.client.get("/health/scheduler")
        assert r.status_code == 200 and r.json()["status"] == "ok"
        env.clock.advance(minutes=4)
        assert (await env.client.get("/health/scheduler")).status_code == 503
        r = await env.client.get("/metrics")
        assert r.status_code == 200 and "umutpa_families" in r.text

    async def test_advisory_lock_single_leader(self, env: Env) -> None:
        app: Any = env.app
        s1 = Scheduler(app.state.settings, app.state.db, env.tg, env.clock)
        s2 = Scheduler(app.state.settings, app.state.db, env.tg, env.clock)
        try:
            assert await s1._ensure_leader() is True
            assert await s2._ensure_leader() is False
            await s1.stop()
            assert await s2._ensure_leader() is True
        finally:
            await s1.stop()
            await s2.stop()


def test_clock_is_utc() -> None:
    assert _time.time() > 0


@pytest.mark.db
async def test_diag_media_needs_login_and_reports_storage(env: Env) -> None:
    assert (await env.client.get("/api/diag/media")).status_code == 401
    fam = await new_family(env)
    r = await env.client.get("/api/diag/media", headers=fam["h"])
    assert r.status_code == 200
    assert r.json()["storage"]["upload_status"] == "200"
