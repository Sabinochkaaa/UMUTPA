"""Агент-собеседник без модели: честные шаблоны, тревога семье, журнал вопросов, изоляция семей."""

from __future__ import annotations

import pytest

from app.agents import companion

from .conftest import Env
from .test_api import new_family, sql


async def ask(env: Env, tok: str, text: str, mode: str = "ask", **extra: str) -> dict:
    r = await env.client.post(f"/api/elder/{tok}/companion", data={"mode": mode, "text": text, **extra})
    assert r.status_code == 200, r.text
    return r.json()


class TestCompanion:
    async def test_time_answer_and_honest_unknown(self, env: Env) -> None:
        fam = await new_family(env)
        tok = fam["elder_token"]
        r = await ask(env, tok, "Сағат неше?")
        assert r["known"] is True and r["topic"] == "time" and r["answer"].startswith("Сәуле апа, қазір")
        r = await ask(env, tok, "Айгүл қашан келеді?")  # в фактах нет — не выдумывает, предлагает позвонить
        assert r["known"] is False and "Айгүл" in r["answer"] and r["distress"] is False

    async def test_distress_alerts_family_once_per_half_hour(self, env: Env) -> None:
        fam = await new_family(env)
        await env.client.patch("/api/family", json={"email": "care@example.com"}, headers=fam["h"])
        tok = fam["elder_token"]
        r = await ask(env, tok, "Мен қорқамын, жалғызбын")
        assert r["distress"] is True
        await ask(env, tok, "мне страшно")
        assert len(await sql("SELECT id FROM notifications WHERE kind = 'distress'")) == 1
        env.clock.advance(minutes=31)
        await ask(env, tok, "мне страшно")
        assert len(await sql("SELECT id FROM notifications WHERE kind = 'distress'")) == 2

    async def test_lost_points_to_lost_button_and_alerts(self, env: Env) -> None:
        fam = await new_family(env)
        await env.client.patch("/api/family", json={"email": "care@example.com"}, headers=fam["h"])
        r = await ask(env, fam["elder_token"], "Мен қайдамын?")
        assert r["lost"] is True and r["distress"] is True and r["topic"] == "place"
        assert "Мен адасып қалдым" in r["answer"] and "білмеймін" not in r["answer"]
        assert len(await sql("SELECT id FROM notifications WHERE kind = 'distress'")) == 1
        r = await ask(env, fam["elder_token"], "Бүгін қандай күн?")
        assert r["lost"] is False

    async def test_talk_starts_from_memory(self, env: Env) -> None:
        fam = await new_family(env)
        m = (await env.client.post("/api/memories", json={"album": "Жұмыс", "title": "Мектепте мұғалім", "year": 1975,
                                                         "text": "Отыз жыл бастауыш сыныпта сабақ берді"},
                                   headers=fam["h"])).json()
        r = await ask(env, fam["elder_token"], "", mode="talk")
        assert r["memory"]["id"] == m["id"] and "Мектепте мұғалім" in r["answer"] and r["topic"] == "memory"

    async def test_journal_is_encrypted_and_isolated(self, env: Env) -> None:
        fam = await new_family(env)
        await ask(env, fam["elder_token"], "Бүгін қандай күн?")
        talks = (await env.client.get("/api/talks", headers=fam["h"])).json()
        assert len(talks) == 1 and talks[0]["said"] == "Бүгін қандай күн?" and talks[0]["mode"] == "ask"
        (row,) = await sql("SELECT said, answer FROM elder_talks")
        assert row.said.startswith("gAAAA") and row.answer.startswith("gAAAA")
        other = await new_family(env, "Басқа апа")
        assert (await env.client.get("/api/talks", headers=other["h"])).json() == []

    async def test_empty_question_and_bad_mode(self, env: Env) -> None:
        fam = await new_family(env)
        r = await ask(env, fam["elder_token"], "")
        assert r["known"] is False
        r = await env.client.post(f"/api/elder/{fam['elder_token']}/companion", data={"mode": "hack", "text": "x"})
        assert r.status_code == 422


@pytest.mark.parametrize(("text", "want"), [
    ("Мне страшно", True), ("я одна дома", True), ("Где я?", True), ("Мен адасып қалдым", True),
    ("Korkuyorum", True), ("I'm scared", True),
    ("Одна таблетка утром?", False), ("Какой сегодня день?", False), ("Айгүл келе ме?", False),
])
def test_distress_words(text: str, want: bool) -> None:
    assert companion.is_distress(text) is want


@pytest.mark.parametrize(("text", "want"), [
    ("Где я?", True), ("Я заблудилась", True), ("Мен қайдамын", True), ("Адасып қалдым", True),
    ("Neredeyim?", True), ("Where am I?", True), ("I'm lost", True),
    ("Где мои очки?", False), ("Мне страшно", False), ("Айгүл қайда?", False),
])
def test_lost_words(text: str, want: bool) -> None:
    assert companion.is_lost(text) is want
