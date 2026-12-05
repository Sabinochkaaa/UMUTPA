"""«Ранние признаки» и сводка для врача: цифры считает код, сигналы — только при заметном ухудшении."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.agents import insights as ins
from app.agents.types import Event, Family, Task

from .conftest import Env
from .test_api import new_family

ZONE = ZoneInfo("Asia/Almaty")
NOW = datetime(2026, 12, 7, 20, 0, tzinfo=ZONE)
FAM = Family(elder_name="Сәуле апа", id=1)
PILL = Task(id=1, type="med", title="Қысымның дәрісі", time=time(9), urgent=True)


def day(n: int, h: int = 9, m: int = 0) -> datetime:
    """n дней назад, в h:m по Алматы."""
    return (NOW - timedelta(days=n)).replace(hour=h, minute=m)


def ev(i: int, n: int, *, status: str = "done", delay: int = 3, by: str = "button") -> Event:
    at = day(n)
    done = status == "done"
    return Event(id=i, task_id=1, scheduled_at=at, status=status,  # type: ignore[arg-type]
                 confirmed_at=at + timedelta(minutes=delay) if done else None, confirmed_by=by if done else None)  # type: ignore[arg-type]


def kinds(x: ins.Insights) -> list[str]:
    return [s.kind for s in x.signals]


def test_stable_month() -> None:
    events = [ev(i, i) for i in range(30)]
    x = ins.build(FAM, [PILL], events, [], [], NOW, "ru")
    assert kinds(x) == ["stable"]
    assert x.total == 30 and x.done == 30 and x.tasks[0].rate == 100 and len(x.weeks) == 4
    assert x.questions == [ins.T["ru"]["q_default"]]


def test_more_misses_and_slower_answers() -> None:
    events = [ev(i, i, delay=3) for i in range(7, 30)]                       # 3 недели: вовремя, через 3 мин
    events += [ev(100 + i, i, status="missed") for i in range(3)]            # последняя неделя: 3 пропуска
    events += [ev(200 + i, i, delay=25) for i in range(3, 7)]                # и отвечает через 25 мин
    x = ins.build(FAM, [PILL], events, [], [], NOW, "kk")
    assert "missed_up" in kinds(x) and "slower" in kinds(x)
    slower = next(s for s in x.signals if s.kind == "slower")
    assert (slower.before, slower.now) == (3, 25)
    assert x.missed == 3 and x.late == 4  # 25 мин > 15 мин для срочного лекарства
    assert len(x.questions) >= 2


def test_questions_night_distress_outside() -> None:
    talks = [ins.Talk(at=day(d, 14), said="Айгүл қашан келеді?") for d in range(5) for _ in range(4)]
    talks += [ins.Talk(at=day(1, 2), said="Мен қайдамын?", distress=True),
              ins.Talk(at=day(3, 3), said="Қорқамын", distress=True)]
    outside = [day(1, 11), day(2, 16)]
    x = ins.build(FAM, [PILL], [ev(i, i) for i in range(30)], talks, outside, NOW, "kk")
    k = kinds(x)
    assert {"questions_up", "repeat_question", "night", "distress", "outside"} <= set(k)
    rep = next(s for s in x.signals if s.kind == "repeat_question")
    assert "Айгүл қашан келеді?" in rep.text and rep.now == 20
    assert x.frequent[0] == {"text": "Айгүл қашан келеді?", "count": 20}


def test_relative_marks_do_not_count_as_elder_delay() -> None:
    events = [ev(i, i, delay=3) for i in range(7, 30)] + [ev(100 + i, i, delay=90, by="relative") for i in range(7)]
    x = ins.build(FAM, [PILL], events, [], [], NOW, "ru")
    assert "slower" not in kinds(x) and x.by_relative == 7


class TestInsightsApi:
    async def test_endpoint_uses_talks_and_is_isolated(self, env: Env) -> None:
        fam = await new_family(env)
        for _ in range(3):
            await env.client.post(f"/api/elder/{fam['elder_token']}/companion",
                                  data={"mode": "ask", "text": "Бүгін қандай күн?"})
        r = await env.client.get("/api/insights?lang=kk", headers=fam["h"])
        assert r.status_code == 200
        body = r.json()
        assert any(s["kind"] == "repeat_question" for s in body["signals"])
        assert body["frequent"][0]["count"] == 3 and body["ai"] is False and body["disclaimer"]
        other = await new_family(env, "Басқа апа")
        o = (await env.client.get("/api/insights", headers=other["h"])).json()
        assert o["frequent"] == [] and [s["kind"] for s in o["signals"]] == ["stable"]
