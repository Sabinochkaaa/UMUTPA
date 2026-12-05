"""Тесты агентов без сети и без ключа: шаблоны, правила, отчёт по демо-данным.
Запуск: cd backend && ../.venv/bin/pytest -q
"""

from __future__ import annotations

import asyncio
from datetime import datetime, time, timedelta, timezone

import pytest

from app import demo_data
from app.agents import intake, reminder, reporter, schedule, texts, watchdog
from app.agents.types import Event, Family, Relative, Task


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)


NOW = datetime(2026, 12, 5, 9, 30, tzinfo=timezone.utc)  # 14:30 в Алматы, суббота


def fam(**kw) -> Family:
    return Family(elder_name="Сәуле апа", language="kk", **kw)


PILL = Task(1, "med", "Қысым дәрісі", time(9, 0), hint="ақ қорап асүйде", urgent=True)


# ---------------------------------------------------------------- тексты

def test_templates_four_languages():
    assert texts.template_phrase("kk", "Сәуле апа", "Қысым дәрісі") == "Сәуле апа, қысым дәрісі уақыты болды."
    assert texts.template_phrase("ru", "Мама", "Таблетка", "белая коробка") == "Мама, пора: таблетка. Белая коробка."
    assert texts.template_phrase("tr", "Saule", "İlaç") == "Saule, ilaç zamanı."
    assert texts.template_phrase("en", "Saule", "Pill") == "Saule, time for: pill."


def test_date_line_and_parts():
    local = datetime(2026, 12, 5, 10, 42)
    assert texts.date_line(local, "kk") == "Сенбі, 5 желтоқсан · Таң"
    assert texts.date_line(datetime(2026, 12, 5, 15, 0), "ru") == "Суббота, 5 декабря · День"
    assert texts.part_of_day(time(23, 30)) == "night"


def test_card_phrase_template():
    assert texts.card_phrase_template("Айгүл", "daughter", "Астанада тұрады", "kk") == \
        "Айгүл, сіздің қызыңыз. Астанада тұрады."
    assert texts.card_phrase_template("Айгуль", "daughter", "живёт в Астане", "ru") == \
        "Айгуль, ваша дочь. Живёт в Астане."


# ---------------------------------------------------------------- напоминатель

def test_phrase_safety():
    assert reminder.phrase_is_safe("Сәуле апа, қысым дәрісін ішетін уақыт болды. Ақ қорап асүйде.")
    assert not reminder.phrase_is_safe("Вы забыли выпить таблетку")
    assert not reminder.phrase_is_safe("один два три четыре пять шесть семь восемь девять десять одиннадцать двенадцать тринадцать")


def test_phrases_fallback_without_key():
    p = asyncio.run(reminder.make_phrases(fam(), PILL))
    assert not p.ai
    assert p.phrase == "Сәуле апа, қысым дәрісі уақыты болды. Ақ қорап асүйде."
    assert "күтіп тұр" in p.repeat_phrase


@pytest.mark.parametrize("utt,intent", [
    ("Иә, іштім.", "done"), ("іштім", "done"), ("да, выпила", "done"), ("Готово", "done"),
    ("evet içtim", "done"), ("yes", "done"),
    ("кейін", "later"), ("қазір емес", "later"), ("потом", "later"), ("не сейчас", "later"),
    ("жоқ", "no"), ("нет", "no"),
    ("іштім бе?", "ask_status"), ("Я пила таблетку?", "ask_status"), ("я уже выпила?", "ask_status"),
    ("içtim mi", "ask_status"),
    ("", "unclear"),
])
def test_rule_intent(utt, intent):
    assert reminder.rule_intent(utt) == intent


def test_contradiction_goes_unclear_without_model():
    assert reminder.rule_intent("иә, кейін") is None
    assert asyncio.run(reminder.understand_reply("иә, кейін")) == "unclear"
    assert asyncio.run(reminder.understand_reply("бла бла")) == "unclear"


def _ev(**kw) -> Event:
    base = dict(id=10, task_id=1, scheduled_at=NOW - timedelta(minutes=5), status="reminded", reminded_count=1)
    base.update(kw)
    return Event(**base)


def test_med_check_only_from_db():
    f = fam()
    assert reminder.med_check(f, [PILL], [], NOW).startswith("Әзірге белгіленбеген")
    assert reminder.med_check(f, [PILL], [_ev(status="missed")], NOW).startswith("Әзірге белгіленбеген")
    done = _ev(status="done", confirmed_at=datetime(2026, 12, 5, 4, 5, tzinfo=timezone.utc))
    assert reminder.med_check(f, [PILL], [done], NOW) == "Иә, дәрі ішілді · 9:05."
    ru = Family(elder_name="Мама", language="ru")
    assert reminder.med_check(ru, [PILL], [done], NOW) == "Да, таблетка выпита в 9:05."


def test_med_check_several():
    evening = Task(6, "med", "Кешкі дәрі", time(21, 0))
    done = _ev(status="done", confirmed_at=datetime(2026, 12, 5, 4, 5, tzinfo=timezone.utc))
    later = Event(11, 6, datetime(2026, 12, 5, 16, 0, tzinfo=timezone.utc))
    out = reminder.med_check(fam(), [PILL, evening], [done, later], NOW)
    assert out.splitlines() == ["Қысым дәрісі — ішілді · 9:05", "Кешкі дәрі — әлі уақыты келген жоқ · 21:00"]


def test_decide():
    f = fam()
    r = reminder.decide("done", f, _ev(), PILL, [PILL], [], NOW)
    assert r.action == "done" and r.answer == "Жарайсыз, Сәуле апа! Белгіленді · 14:30"
    r = reminder.decide("later", f, _ev(), PILL, [PILL], [], NOW)
    assert r.action == "snooze" and r.snooze_until == NOW + timedelta(minutes=15)
    assert "15 минуттан" in r.answer
    r = reminder.decide("later", f, _ev(snooze_count=2), PILL, [PILL], [], NOW)
    assert r.action == "none"
    r = reminder.decide("no", f, _ev(), PILL, [PILL], [], NOW)
    assert r.action == "none" and r.answer == "Жарайды. Ақ қорап асүйде."
    r = reminder.decide("unclear", f, _ev(), PILL, [PILL], [], NOW)
    assert r.action == "none" and "Дайын" in r.answer


def test_handle_voice_without_key_is_unclear():
    r = asyncio.run(reminder.handle_voice(fam(), b"x", "a.webm", _ev(), PILL, [PILL], [], NOW))
    assert r.intent == "unclear" and r.action == "none" and r.answer_audio_url is None


# ---------------------------------------------------------------- расписание

def test_schedule_and_repeat_format():
    f = fam()
    wed = Task(7, "meeting", "Терапевт", time(15, 0), {"type": "once", "date": "2026-12-09"})
    weekly = Task(8, "task", "Серуен", time(17, 0), {"type": "weekly", "days": [1, 3, 5]})
    assert schedule.format_repeat(wed.repeat, "ru") == "Ср, 9 декабря"
    assert schedule.format_repeat(weekly.repeat, "kk") == "Дс, Ср, Жм"
    assert schedule.format_repeat({"type": "weekly", "days": [1, 2, 3, 4, 5]}, "ru") == "По будням"
    nxt = schedule.next_occurrence(wed, f, NOW)
    assert nxt == datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
    # 9:00 ещё не прошло? NOW = 14:30 Алматы → следующая таблетка завтра
    assert schedule.first_reminder_text([PILL], f, NOW, "ru") == "Первое напоминание: завтра, 09:00"
    due = schedule.due_now([PILL], f, datetime(2026, 12, 5, 4, 0, 30, tzinfo=timezone.utc))
    assert len(due) == 1


# ---------------------------------------------------------------- приёмщик

def test_intake_without_key_raises():
    with pytest.raises(intake.AgentUnavailable):
        asyncio.run(intake.intake(fam(), text="маме в 9 таблетку", now=NOW))


def test_clean_task_marks_uncertain():
    raw = {"type": "med", "icon": "pill", "title": "Кешкі дәрі", "title_relative": "Вечерняя таблетка",
           "hint": "", "time": "вечером", "repeat": {"type": "weekly", "days": [], "date": ""},
           "urgent": True, "phrase": "Вы забыли таблетку", "repeat_phrase": "", "uncertain": []}
    t = intake.clean_task(raw, fam(), NOW.date())
    assert t.time == "" and "time" in t.uncertain and "repeat" in t.uncertain
    assert t.repeat == {"type": "daily"}
    assert "забыли" not in t.phrase  # небезопасная фраза заменена шаблоном


def test_render_draft_message():
    d = intake.Draft(tasks=[intake.DraftTask(
        type="med", icon="pill", title="Қысым дәрісі", title_relative="Таблетка от давления",
        hint="ақ қорап асүйде", time="09:00", repeat={"type": "daily"}, urgent=True,
        phrase="Сәуле апа, қысым дәрісін ішетін уақыт болды. Ақ қорап асүйде.", repeat_phrase="…")],
        question="", options=[], reply="", reply_lang="ru")
    msg = intake.render_draft_message(d, fam(), "ru")
    assert "💊 Таблетка от давления\nКаждый день · 09:00 · срочно" in msg
    assert "Сәуле апа услышит: «Сәуле апа, қысым" in msg and msg.endswith("Всё верно?")
    assert intake.Draft.from_json(d.to_json()) == d


# ---------------------------------------------------------------- дежурный

RELS = [Relative(1, "Айгүл", telegram_id=101, language="kk", notify_order=1),
        Relative(2, "Ерлан", telegram_id=102, language="ru", notify_order=2)]


def test_watchdog_repeat_then_missed_then_escalate():
    f = fam(last_seen_at=NOW)
    start = NOW - timedelta(minutes=6)
    e = _ev(scheduled_at=start)
    acts = watchdog.check(f, [PILL], [e], RELS, NOW)
    assert any(isinstance(a, watchdog.RemindAgain) for a in acts)  # 1/3 от 15 мин = 5 мин

    e = _ev(scheduled_at=NOW - timedelta(minutes=16), reminded_count=3)
    acts = watchdog.check(f, [PILL], [e], RELS, NOW)
    kinds = [type(a).__name__ for a in acts]
    assert kinds == ["MarkMissed", "Notify", "SetNotified"]
    note = acts[1]
    assert note.telegram_id == 101 and note.text.startswith("⚠️ Өткізіп алынды: Қысым дәрісі · 14:14")
    assert "3 рет еске салынды · телефон байланыста" in note.text
    assert [b.kind for b in note.buttons] == ["ill_call", "already_done", "snooze", "open"]

    e = _ev(status="missed", notified=[1], notified_at=NOW - timedelta(minutes=11))
    acts = watchdog.check(f, [PILL], [e], RELS, NOW)
    assert acts[0].telegram_id == 102 and acts[0].text.startswith("Нет реакции 11 мин.")

    e.claimed_by = 1  # Айгүл нажала «Я позвоню» — дальше не пересылаем
    assert watchdog.check(f, [PILL], [e], RELS, NOW) == []


def test_watchdog_demo_and_phone():
    f = fam(demo_mode=True, last_seen_at=NOW - timedelta(minutes=3))
    e = _ev(scheduled_at=NOW - timedelta(seconds=21))
    acts = watchdog.check(f, [PILL], [e], RELS, NOW)
    assert isinstance(acts[0], watchdog.MarkMissed)
    offline = [a for a in acts if isinstance(a, watchdog.Notify) and a.kind == "offline"]
    assert len(offline) == 2 and offline[1].text.startswith("📵 Телефон не на связи: Сәуле апа")
    assert isinstance(acts[-1], watchdog.SetPhoneAlert) and acts[-1].alerted

    back = fam(last_seen_at=NOW)
    acts = watchdog.check(back, [PILL], [], RELS, NOW, phone_alerted=True)
    assert acts[0].text == "✅ Телефон қайта байланыста: Сәуле апа"


def test_watchdog_snoozed():
    f = fam(last_seen_at=NOW)
    e = _ev(status="snoozed", snoozed_until=NOW - timedelta(seconds=10))
    assert isinstance(watchdog.check(f, [PILL], [e], RELS, NOW)[0], watchdog.RemindAgain)
    e = _ev(status="snoozed", snoozed_until=NOW + timedelta(minutes=5))
    assert watchdog.check(f, [PILL], [e], RELS, NOW) == []


# ---------------------------------------------------------------- отчётчик на демо-данных

def test_demo_report_patterns():
    now = datetime(2026, 12, 5, 17, 0, tzinfo=timezone.utc)  # 22:00 в Алматы
    f = demo_data.family()
    ts = demo_data.tasks(now.astimezone(f.zone).date())
    events, outages = demo_data.week_events(now)
    rep = reporter.build_report(f, ts, events, demo_data.relatives(), "week", now, outages, "ru")
    kinds = {(p.kind, p.task_id): p for p in rep.patterns}
    assert kinds[("missed_streak", 6)].count == 3
    assert ("no_misses", 1) in kinds
    assert kinds[("offline", None)].count == 45
    assert rep.days_without_misses < 7 and rep.missed_week >= 3

    day = reporter.build_report(f, ts, events, demo_data.relatives(), "day", now, outages, "kk")
    assert [m.title for m in day.missed] == ["Кешкі дәрі"]
    assert day.disclaimer.startswith("Бұл бақылау")
    assert asyncio.run(reporter.summarize(f, day, "kk", now)) is None  # без модели вывода нет
    msg = reporter.render_evening(f, day, "ru", now)
    assert msg.startswith("🌙 Итог дня · суббота, 5 декабря\nСәуле апа")
    assert "❌ Пропущено: Кешкі дәрі · 21:00" in msg and "💬" not in msg


def test_med_check_one_line_per_medicine():
    """«Напомнить сейчас» создаёт второе событие той же таблетки: ответ один, по последнему приёму."""
    from datetime import datetime, timezone
    from datetime import time as dtime

    from app.agents import reminder
    from app.agents.types import Event, Family, Task

    fam = Family(id=1, elder_name="Сәуле апа", language="kk", tz="Asia/Almaty")
    morning = Task(1, "med", "Қысым дәрісі", dtime(9, 0), {"type": "daily"})
    evening = Task(6, "med", "Кешкі дәрі", dtime(21, 0), {"type": "daily"})
    utc = timezone.utc
    evs = [
        Event(1, 1, datetime(2026, 12, 5, 4, 0, tzinfo=utc), "done", confirmed_at=datetime(2026, 12, 5, 4, 5, tzinfo=utc)),
        Event(2, 1, datetime(2026, 12, 5, 10, 0, tzinfo=utc), "done", confirmed_at=datetime(2026, 12, 5, 10, 1, tzinfo=utc)),
        Event(3, 6, datetime(2026, 12, 5, 16, 0, tzinfo=utc), "pending"),
    ]
    out = reminder.med_check(fam, [morning, evening], evs, datetime(2026, 12, 5, 10, 2, tzinfo=utc))
    lines = out.splitlines()
    assert len(lines) == 2
    assert "15:01" in lines[0] and "9:05" not in out


async def test_tts_prefers_elevenlabs_and_falls_back(monkeypatch):
    from app.services import tts

    calls = []

    async def fake_el(text, lang, voice, timeout):
        calls.append((lang, tts.voice_key(voice)))
        return b"ID3el"

    monkeypatch.setattr(tts, "_elevenlabs", fake_el)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert await tts.synthesize("Сәуле апа", "kk", voice="brian") == b"ID3el"
    assert calls == [("kk", "brian")]
    assert tts.voice_key("nobody") == "matilda" and tts.voice_key("LILY") == "lily"

    async def down(*a, **k):
        return None

    monkeypatch.setattr(tts, "_elevenlabs", down)
    assert await tts.synthesize("Сәуле апа", "kk") is None  # нет ни ElevenLabs, ни OpenAI: голос браузера


async def test_tts_storage_failure_is_not_fatal(monkeypatch):
    """Сбой Storage не роняет запрос: озвучки нет, экран говорит голосом браузера."""
    from app.services import tts

    async def fake_synth(*_a, **_k):
        return b"mp3"

    async def broken_sink(_data, _ext):
        raise RuntimeError("bucket not found")

    monkeypatch.setattr(tts, "synthesize", fake_synth)
    monkeypatch.setattr(tts, "_sink", broken_sink)
    assert await tts.synthesize_to_media("Сәлем", "kk") is None


async def test_storage_creates_missing_bucket():
    import httpx

    from app.services.storage import SupabaseStorage

    calls: list[tuple[str, str]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append((req.method, req.url.path))
        if req.method == "GET":
            return httpx.Response(400, json={"message": "Bucket not found"})
        return httpx.Response(200, json={"name": "media"})

    st = SupabaseStorage("https://x.supabase.co", "sb_secret_test", "media")
    st._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    await st.ensure_bucket()
    assert calls == [("GET", "/storage/v1/bucket/media"), ("POST", "/storage/v1/bucket")]
    await st.aclose()


async def test_demo_backfill_sets_missing_photos_only():
    from types import SimpleNamespace as NS

    from scripts.seed_demo import _backfill_photos

    fam = NS(id=1, elder_photo_key=None)
    pill, walk = NS(type="med", photo_key=None), NS(type="task", photo_key=None)
    cards = [NS(name="Айгүл", photo_key=None), NS(name="Ерлан", photo_key="1/photo/own.webp"), NS(name="X", photo_key=None)]

    class Repo:
        async def tasks(self, _fid):
            return [pill, walk]

        async def cards(self, _fid):
            return cards

    assert await _backfill_photos(Repo(), fam) == 3
    assert fam.elder_photo_key == "/demo/saule.webp" and pill.photo_key == "/demo/pill-box.webp"
    assert walk.photo_key is None
    assert [c.photo_key for c in cards] == ["/demo/aigul.webp", "1/photo/own.webp", None]
    assert await _backfill_photos(Repo(), fam) == 0
