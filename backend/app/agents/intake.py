"""Агент-приёмщик: свободный текст, голосовое или фото рецепта → черновик задач.

В расписание ничего не попадает без кнопки «Подтвердить». Поля, в которых
агент не уверен, перечислены в `uncertain` и подсвечиваются. Если не хватает
главного (например, времени вечернего приёма), агент задаёт ОДИН вопрос
с вариантами ответа-кнопками.

Сервер хранит результат в drafts.parsed (jsonb) как `Draft.to_json()`.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime

from ..services.openai_client import data_field, strict_object, structured, with_fallback
from ..services.stt import transcribe
from . import texts
from .reminder import phrase_is_safe
from .schedule import format_repeat
from .types import Family

ICONS = ("pill", "doctor", "walk", "food", "water", "call", "sleep", "other")
BOT_EMOJI = {"pill": "💊", "doctor": "🩺", "walk": "🚶", "food": "🍲", "water": "💧",
             "call": "📞", "sleep": "🛏", "other": "📌"}


@dataclass
class DraftTask:
    type: str                 # med / meeting / task
    icon: str                 # pill, doctor, walk… — для 3D-иконки и эмодзи в боте
    title: str                # на языке пожилого — уходит в tasks.title
    title_relative: str       # то же на языке родственника — только для показа
    hint: str                 # на языке пожилого
    time: str                 # "HH:MM" или "" если неизвестно
    repeat: dict              # jsonb повтора
    urgent: bool
    phrase: str               # фраза напоминания на языке пожилого
    repeat_phrase: str
    uncertain: list[str] = field(default_factory=list)   # title, time, repeat, date, hint


@dataclass
class Draft:
    tasks: list[DraftTask]
    question: str             # один уточняющий вопрос на языке родственника или ""
    options: list[str]        # варианты-кнопки к вопросу: ["20:00", "21:00", "22:00"]
    reply: str                # короткий ответ родственнику на его языке
    reply_lang: str           # kk / ru / tr / en
    ai: bool = True

    def to_json(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_json(data: dict) -> "Draft":
        tasks = [DraftTask(**t) for t in data.get("tasks", [])]
        return Draft(tasks=tasks, **{k: v for k, v in data.items() if k != "tasks"})


SYSTEM = """You are the intake agent of a reminder assistant for an elderly person with memory problems.
A relative describes in free text (Kazakh, Russian, Turkish or English, possibly mixed) or a prescription photo what the elderly person must do.
Turn it into reminder tasks.

The elderly person: name "{name}", reminder language {elder_lang}. Family notes: {notes}.
Today is {today} ({weekday}), time zone {tz}.

For every task:
- type: med (medicine), meeting (doctor, visit, guest), task (water, food, walk, call, anything else).
- icon: pill, doctor, walk, food, water, call, sleep or other.
- title: 1-4 words in {elder_lang}. title_relative: the same title in the relative's language.
- hint: where/how, in {elder_lang} (e.g. "white box in the kitchen"), "" if none. Keep the relative's facts, add nothing.
- time: "HH:MM" 24h. Vague words map to: morning/утром/таңертең 09:00, afternoon/днём/күндіз 13:00, evening/вечером/кешке 19:00, before sleep/перед сном/ұйықтар алдында 21:30 — and then add "time" to uncertain. Unknown time: "" and add "time" to uncertain.
- repeat: {{"type":"daily","days":[],"date":""}} for every day; {{"type":"weekly","days":[1,3,5],"date":""}} for weekdays (1=Monday … 7=Sunday); {{"type":"once","days":[],"date":"YYYY-MM-DD"}} for a single date. "On Wednesday" without "every" = once, the nearest coming Wednesday. Medicines without a schedule word are daily, mark "repeat" uncertain.
- urgent: true for medicines, false otherwise unless the relative says it is important.
- phrase: the spoken reminder in {elder_lang}: at most 12 words, addresses "{name}" exactly as written, one action, warm, polite (сіз / вы / siz). Include the hint briefly if useful. Russian: no gendered past tense.
- repeat_phrase: shorter second reminder in {elder_lang}, at most 9 words.
- uncertain: names of fields you guessed: title, time, repeat, date, hint.

Never give medical advice, never change or add doses or medicines. Copy dosage only as the relative wrote it (it may go into title, e.g. "Аспирин 1 таблетка").
For a photo: read only what is clearly written; anything unreadable goes to uncertain. Never invent.
Never use the words dementia, forgot, "don't forget" in phrases.

Generic titles are fine ("таблетка от давления"): never ask for brand names or doses. Clear times like "в 9", "at 15", "сағат 3-те" (3 pm for visits) are certain.
question: ONE short question in the relative's language, only if a time, day or the task itself is missing or ambiguous; otherwise "". Never ask whether a medicine is daily when the text gives a time or a part of day: daily is the default, just mark "repeat" uncertain. options: 2-4 short answer buttons for it (e.g. times "20:00", "21:00", "22:00"), [] if no question.
reply: one short sentence to the relative in the relative's language, e.g. "Вот что получилось. Проверьте:". reply_lang: kk, ru, tr or en — the language the relative wrote in (Kazakh if mostly Kazakh).
If the message is not about tasks at all, return no tasks and ask what should be scheduled."""

REPEAT_SCHEMA = strict_object({
    "type": {"type": "string", "enum": ["daily", "weekly", "once"]},
    "days": {"type": "array", "items": {"type": "integer"}},
    "date": {"type": "string"},
})
TASK_SCHEMA = strict_object({
    "type": {"type": "string", "enum": ["med", "meeting", "task"]},
    "icon": {"type": "string", "enum": list(ICONS)},
    "title": {"type": "string"},
    "title_relative": {"type": "string"},
    "hint": {"type": "string"},
    "time": {"type": "string"},
    "repeat": REPEAT_SCHEMA,
    "urgent": {"type": "boolean"},
    "phrase": {"type": "string"},
    "repeat_phrase": {"type": "string"},
    "uncertain": {"type": "array", "items": {"type": "string",
                                              "enum": ["title", "time", "repeat", "date", "hint"]}},
})
DRAFT_SCHEMA = strict_object({
    "tasks": {"type": "array", "items": TASK_SCHEMA},
    "question": {"type": "string"},
    "options": {"type": "array", "items": {"type": "string"}},
    "reply": {"type": "string"},
    "reply_lang": {"type": "string", "enum": list(texts.LANGS)},
})

_TIME = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


class AgentUnavailable(Exception):
    """Модель не ответила: бот просит повторить позже или заполнить форму на сайте."""


def _clean_repeat(r: dict, uncertain: set[str], today: date) -> dict:
    kind = r.get("type")
    if kind == "weekly":
        days = sorted({d for d in r.get("days", []) if isinstance(d, int) and 1 <= d <= 7})
        if not days:
            uncertain.add("repeat")
            return {"type": "daily"}
        return {"type": "daily"} if len(days) == 7 else {"type": "weekly", "days": days}
    if kind == "once":
        try:
            d = date.fromisoformat(r.get("date", ""))
        except ValueError:
            uncertain.add("date")
            return {"type": "once", "date": today.isoformat()}
        if d < today:
            uncertain.add("date")
        return {"type": "once", "date": d.isoformat()}
    return {"type": "daily"}


def clean_task(raw: dict, family: Family, today: date) -> DraftTask:
    lang = texts.lang_or_default(family.language)
    uncertain = set(raw.get("uncertain", []))
    t = raw.get("time", "").strip()
    m = _TIME.match(t)
    if m:
        t = f"{int(m.group(1)):02d}:{m.group(2)}"
    else:
        t = ""
        uncertain.add("time")
    title = raw.get("title", "").strip()[:60] or raw.get("title_relative", "").strip()[:60]
    if not title:
        uncertain.add("title")
    hint = raw.get("hint", "").strip()[:120]
    phrase = raw.get("phrase", "").strip()
    if not phrase_is_safe(phrase):
        phrase = texts.template_phrase(lang, family.elder_name, title or "…", hint)
    repeat_phrase = raw.get("repeat_phrase", "").strip()
    if not phrase_is_safe(repeat_phrase, max_words=10):
        repeat_phrase = texts.template_phrase(lang, family.elder_name, title or "…", hint, repeat=True)
    return DraftTask(
        type=raw.get("type", "task") if raw.get("type") in ("med", "meeting", "task") else "task",
        icon=str(raw.get("icon")) if raw.get("icon") in ICONS else "other",
        title=title,
        title_relative=raw.get("title_relative", "").strip()[:60] or title,
        hint=hint,
        time=t,
        repeat=_clean_repeat(raw.get("repeat") or {}, uncertain, today),
        urgent=bool(raw.get("urgent")),
        phrase=phrase,
        repeat_phrase=repeat_phrase,
        uncertain=sorted(uncertain),
    )


async def intake(family: Family, *, text: str = "", image_data_url: str | None = None,
                 now: datetime, relative_lang: str | None = None) -> Draft:
    """Черновик. Без ключа или при сбое модели бросает AgentUnavailable."""
    if not text.strip() and not image_data_url:
        raise ValueError("empty input")
    # Только data: URL, собранный сервером из проверенного файла: иначе OpenAI скачает любой адрес.
    if image_data_url and not image_data_url.startswith(("data:image/jpeg;base64,", "data:image/png;base64,",
                                                         "data:image/webp;base64,")):
        raise ValueError("image must be a server-built data URL")
    elder_lang = texts.lang_or_default(family.language)
    local = now.astimezone(family.zone)
    system = SYSTEM.format(
        name=data_field(family.elder_name, 60), elder_lang=texts.LANG_NAME[elder_lang],
        notes=data_field(family.notes, 300) or "-",
        today=local.date().isoformat(), weekday=texts.WEEKDAY["en"][local.weekday()], tz=family.tz,
    )
    content: list[dict] = []
    if text.strip():
        content.append({"type": "input_text", "text": text.strip()[:4000]})
    if image_data_url:
        content.append({"type": "input_text", "text": "Prescription or note photo:"})
        content.append({"type": "input_image", "image_url": image_data_url, "detail": "high"})
    if relative_lang:
        content.append({"type": "input_text",
                        "text": f"(Relative's interface language: {texts.LANG_NAME.get(relative_lang, 'Russian')})"})

    async def run() -> Draft:
        data = await structured(name="draft", schema=DRAFT_SCHEMA, system=system,
                                input=[{"role": "user", "content": content}], timeout=40)
        tasks = [clean_task(t, family, local.date()) for t in data["tasks"]][:12]
        options = [o.strip()[:24] for o in data["options"] if o.strip()][:4] if data["question"] else []
        return Draft(tasks=tasks, question=data["question"].strip(), options=options,
                     reply=data["reply"].strip(), reply_lang=data["reply_lang"], ai=True)

    result, ai = await with_fallback("intake", run, lambda: None)  # type: ignore[arg-type,return-value]
    if not ai or result is None:
        raise AgentUnavailable()
    return result


async def intake_voice(family: Family, audio: bytes, filename: str, *, now: datetime,
                       relative_lang: str = "ru") -> tuple[str, Draft]:
    """Голосовое родственника из бота: распознать и разобрать. (текст, черновик)."""
    lang = relative_lang if relative_lang in texts.LANGS else "ru"
    heard = await transcribe(audio, filename, lang, timeout=30)
    if not heard:
        raise AgentUnavailable()
    return heard, await intake(family, text=heard, now=now, relative_lang=relative_lang)


async def answer_question(family: Family, draft: Draft, answer: str, *, now: datetime) -> Draft:
    """Родственник нажал вариант («21:00») или ответил текстом: пересобрать черновик."""
    summary = "; ".join(
        f"{t.title_relative} {t.time or '?'} {t.repeat}" for t in draft.tasks
    )
    text = (f"Current draft: {summary}.\nAgent asked: {draft.question}\nRelative answered: {answer}\n"
            "Return the full corrected list of tasks.")
    return await intake(family, text=text, now=now, relative_lang=draft.reply_lang)


# ---------------------------------------------------------------- сообщения бота

BOT = {
    "ru": {"head": "Вот что получилось. Проверьте:", "urgent": "срочно", "hint": "Подсказка: {h}",
           "hears": "{name} услышит: «{p}»", "ask": "Всё верно?", "unsure": "⚠️ Агент не уверен — проверьте",
           "no_time": "время?"},
    "kk": {"head": "Міне, нәтиже. Тексеріңіз:", "urgent": "шұғыл", "hint": "Кеңес: {h}",
           "hears": "{name} естиді: «{p}»", "ask": "Бәрі дұрыс па?", "unsure": "⚠️ Агент сенімді емес — тексеріңіз",
           "no_time": "уақыты?"},
}


def render_draft_message(draft: Draft, family: Family, lang: str) -> str:
    """Текст сообщения бота с черновиком (раздел 6). Кнопки ставит бот:
    [✅ Подтвердить] [✏️ Изменить → startapp=draft_<id>] [✖ Отменить]."""
    ui = "kk" if lang == "kk" else "ru"
    b = BOT[ui]
    if not draft.tasks:  # агент ничего не понял: только его вопрос, без «Вот что получилось»
        return draft.question or b["ask"]
    parts = [b["head"]]
    for t in draft.tasks:
        lines = [f"{BOT_EMOJI.get(t.icon, '📌')} {t.title_relative if ui != family.language else t.title}"]
        meta = [format_repeat(t.repeat, ui), t.time or b["no_time"]]
        if t.urgent:
            meta.append(b["urgent"])
        lines.append(" · ".join(meta))
        if t.hint:
            lines.append(b["hint"].format(h=t.hint))
        lines.append(b["hears"].format(name=family.elder_name, p=t.phrase))
        if t.uncertain:
            lines.append(b["unsure"])
        parts.append("\n".join(lines))
    if draft.question:
        parts.append(draft.question)
    else:
        parts.append(b["ask"])
    return "\n\n".join(parts)
