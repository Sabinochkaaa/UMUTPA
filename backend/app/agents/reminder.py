"""Агент-напоминатель.

1. `prepare_task` — при подтверждении задачи: фраза + фраза повтора + два mp3.
   В момент напоминания модель не нужна, аудио уже лежит в media/.
2. `understand_reply` — что сказал человек: done / later / ask_status / no / unclear.
   Сначала быстрые правила по словам, модель только если правила не уверены.
   Непонятное никогда не засчитывается как «сделано».
3. `med_check` / `status_answer` — ответ «Я пила таблетку?» только по событиям в базе.
4. `handle_voice` — весь путь голосового ответа для POST /api/elder/{token}/voice.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from ..services.openai_client import data_field, strict_object, structured, with_fallback
from ..services.stt import transcribe
from ..services.tts import synthesize_to_media
from . import texts
from .types import Event, Family, Task

MAX_WORDS = 12
MAX_CHARS = 140
SNOOZE_MINUTES = 15
MAX_SNOOZES = 2
DEMO_SNOOZE_SECONDS = 60

BANNED = re.compile(
    r"деменц|забыл|забуд|забыв|ұмыт|demans|unut|dement|forg[oe]t|alzheimer|альцгейм",
    re.IGNORECASE,
)

Intent = Literal["done", "later", "ask_status", "no", "unclear"]


def word_count(s: str) -> int:
    return len([w for w in re.split(r"\s+", s.strip()) if re.search(r"\w", w)])


def phrase_is_safe(s: str, max_words: int = MAX_WORDS) -> bool:
    s = s.strip()
    return bool(s) and len(s) <= MAX_CHARS and word_count(s) <= max_words and not BANNED.search(s)


# ---------------------------------------------------------------- фразы

@dataclass
class Phrases:
    phrase: str
    repeat_phrase: str
    ai: bool


PHRASE_SYSTEM = """You write spoken reminders for an elderly person with memory problems.
Write in {lang_name} only, whatever language the task fields are in. Translate the task title and hint if needed.

Rules:
- Address the person by name exactly as given: "{name}". Do not inflect or change the name.
- "phrase": at most 12 words, one action, simple everyday words, warm tone. Add the hint as a short second sentence if it helps find the thing.
- "repeat_phrase": the second, shorter reminder (at most 9 words) said if there was no answer. Gentle, e.g. "the pill is waiting for you".
- Never use the words dementia, forgot, forget, "don't forget" (and their translations), never scold.
- No medical advice, never add or change a dose, only what the family wrote.
- Russian: use formal «вы» or impersonal phrasing, never gendered past tense (no «выпила/выпил»).
- Kazakh: polite «сіз» forms (ішіңіз, барасыз). Turkish: polite -iniz forms.
- No emoji, no quotes, no markdown.

Examples (name Сәуле апа):
kk: Сәуле апа, қысым дәрісін ішетін уақыт болды. Ақ қорап асүйде. | repeat: Сәуле апа, дәрі күтіп тұр. Ақ қорап асүйде.
kk: Сәуле апа, бір стақан су ішіңізші. | kk: Сәуле апа, серуендейтін уақыт. Пальтоңызды киіңіз.
ru: Сәуле апа, пора выпить таблетку от давления. Белая коробка на кухне. | repeat: Сәуле апа, таблетка ждёт вас. Белая коробка на кухне.
ru: Сәуле апа, сегодня в три часа к врачу. Айгуль заедет за вами.
tr: Saule Teyze, tansiyon ilacınızın vakti geldi. Beyaz kutu mutfakta. | repeat: Saule Teyze, ilacınız sizi bekliyor.
en: Saule, it's time for your blood pressure pill. White box, kitchen. | repeat: Saule, your pill is waiting. White box, kitchen.
"""

PHRASE_SCHEMA = strict_object({
    "phrase": {"type": "string"},
    "repeat_phrase": {"type": "string"},
})

TYPE_WORD = {"med": "medicine", "meeting": "appointment or visit", "task": "everyday task"}


def fallback_phrases(family: Family, task: Task) -> Phrases:
    lang = texts.lang_or_default(family.language)
    return Phrases(
        phrase=texts.template_phrase(lang, family.elder_name, task.title, task.hint),
        repeat_phrase=texts.template_phrase(lang, family.elder_name, task.title, task.hint, repeat=True),
        ai=False,
    )


async def make_phrases(family: Family, task: Task) -> Phrases:
    lang = texts.lang_or_default(family.language)
    fb = fallback_phrases(family, task)

    async def run() -> Phrases:
        data = await structured(
            name="reminder_phrase",
            schema=PHRASE_SCHEMA,
            system=PHRASE_SYSTEM.format(lang_name=texts.LANG_NAME[lang], name=data_field(family.elder_name, 60)),
            input=(
                f"Task type: {TYPE_WORD.get(task.type, 'task')}\n"
                f"Title: {task.title}\nHint: {task.hint or '-'}\n"
                f"Time: {texts.fmt_hhmm(task.time)}\nUrgent: {'yes' if task.urgent else 'no'}\n"
                f"Family notes about the person: {family.notes or '-'}"
            ),
            timeout=20,
        )
        phrase = data["phrase"].strip()
        repeat = data["repeat_phrase"].strip()
        # Модель нарушила правила: берём шаблон только для этой фразы.
        return Phrases(
            phrase=phrase if phrase_is_safe(phrase) else fb.phrase,
            repeat_phrase=repeat if phrase_is_safe(repeat) else fb.repeat_phrase,
            ai=True,
        )

    result, _ = await with_fallback("phrase", run, lambda: fb)
    return result


@dataclass
class Prepared:
    phrase: str
    repeat_phrase: str
    audio_url: str | None
    repeat_audio_url: str | None
    ai: bool


async def prepare_task(family: Family, task: Task, *, keep_phrase: bool = False) -> Prepared:
    """Вызывать при подтверждении черновика и при изменении названия/подсказки.

    keep_phrase=True: родственник сам исправил фразу в черновике — не переписываем,
    только озвучиваем (и делаем фразу повтора шаблоном, если её нет).
    Старые файлы удаляет вызывающий: services.tts.delete_media(url).
    """
    if keep_phrase and task.phrase:
        phrase = task.phrase
        repeat = task.repeat_phrase or fallback_phrases(family, task).repeat_phrase
        ai = False
    else:
        p = await make_phrases(family, task)
        phrase, repeat, ai = p.phrase, p.repeat_phrase, p.ai
    lang = texts.lang_or_default(family.language)
    audio, repeat_audio = await asyncio.gather(
        synthesize_to_media(phrase, lang, voice=family.voice), synthesize_to_media(repeat, lang, voice=family.voice)
    )
    return Prepared(phrase, repeat, audio, repeat_audio, ai)


# ---------------------------------------------------------------- ответ голосом

# Правила по словам (раздел 7 «Как понимать ответ голосом»). Порядок проверки важен.
_Q = [r"іштім бе", r"ішкенмін бе", r"ішкем бе", r"\bбе\??$", r"\bма\??$", r"\bме\??$",
      r"я (уже )?(пила|пил|выпила|выпил|принимала|принимал)", r"\bпила ли\b", r"\bвыпита\??$",
      r"\bmi(yim)?\??$", r"içtim mi", r"did i", r"have i"]
_LATER = [r"кейін", r"кейінірек", r"қазір емес", r"позже", r"потом", r"не сейчас", r"попозже",
          r"\bsonra\b", r"şimdi değil", r"\blater\b", r"not now"]
_NO = [r"^жоқ\b", r"\bжоқ$", r"^нет\b", r"\bнет$", r"^hayır\b", r"^no\b", r"\bno$"]
_DONE = [r"\bиә\b", r"\bия\b", r"іштім", r"ішттім", r"жасадым", r"\bболды\b", r"\bдайын\b",
         r"орындадым", r"\bда\b", r"выпила", r"выпил", r"сделала", r"сделал", r"готово",
         r"приняла", r"принял", r"\bevet\b", r"içtim", r"yaptım", r"\btamam\b",
         r"\byes\b", r"\bdone\b", r"took it", r"i did"]


def _norm(s: str) -> str:
    s = s.lower().replace("ё", "е").strip()
    s = re.sub(r"[«»\"'.,!…]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def rule_intent(utterance: str) -> Intent | None:
    s = _norm(utterance)
    if not s:
        return "unclear"
    if any(re.search(p, s) for p in _Q):
        return "ask_status"
    hits: set[str] = set()
    if any(re.search(p, s) for p in _LATER):
        hits.add("later")
    elif any(re.search(p, s) for p in _NO):  # «не сейчас» уже ушло в later
        hits.add("no")
    if any(re.search(p, s) for p in _DONE):
        hits.add("done")
    if len(hits) == 1:
        return hits.pop()  # type: ignore[return-value]
    return None  # ничего или противоречие («иә, кейін») — решает модель


INTENT_SYSTEM = """An elderly person answered a spoken reminder. Classify the answer.
The utterance is a speech-to-text transcript in Kazakh, Russian, Turkish or English and may contain recognition errors.
Intents:
- done: they say the task is done now (yes, I took it, іштім, выпила, içtim).
- later: they ask to do it later (кейін, позже, sonra).
- ask_status: they ask whether they already did it today (іштім бе?, я пила?, içtim mi?).
- no: plain refusal or "no" without asking to postpone (жоқ, нет, hayır).
- unclear: anything else, noise, mixed or contradictory answers.
When unsure, answer unclear. Never guess done."""

INTENT_SCHEMA = strict_object({
    "intent": {"type": "string", "enum": ["done", "later", "ask_status", "no", "unclear"]},
})


async def understand_reply(utterance: str, task_title: str | None = None) -> Intent:
    quick = rule_intent(utterance)
    if quick is not None:
        return quick

    async def run() -> Intent:
        data = await structured(
            name="reply_intent", schema=INTENT_SCHEMA, system=INTENT_SYSTEM,
            input=f"Reminder: {task_title or '-'}\nAnswer: {utterance}", timeout=8,
        )
        return data["intent"]

    result, _ = await with_fallback("intent", run, lambda: "unclear")
    return result


# ---------------------------------------------------------------- «Таблетка выпита?»

def _local(dt: datetime, family: Family) -> datetime:
    return dt.astimezone(family.zone)


def med_check(family: Family, tasks: list[Task], events_today: list[Event], now: datetime) -> str:
    """Ответ кнопки «Таблетка выпита?» и голосового вопроса. Только по базе.

    Никогда не «вы не пили»: только «пока не отмечено».
    """
    lang = texts.lang_or_default(family.language)
    meds = {t.id: t for t in tasks if t.type == "med"}
    med_events = sorted((e for e in events_today if e.task_id in meds), key=lambda e: e.scheduled_at)
    if not med_events:
        return texts.elder_text(lang, "check_none")
    done = [e for e in med_events if e.status == "done" and e.confirmed_at]
    if len(med_events) == 1 or (len(meds) == 1):
        if done:
            last = max(done, key=lambda e: e.confirmed_at)  # type: ignore[arg-type,return-value]
            return texts.elder_text(lang, "check_done", time=texts.fmt_time(_local(last.confirmed_at, family)))  # type: ignore[arg-type]
        return texts.elder_text(lang, "check_none")
    # Одна строка на лекарство: «Напомнить сейчас» и повторы дают несколько событий на задачу,
    # пожилому нужен один ответ — когда выпито последний раз, иначе ближайшее или открытое.
    by_task: dict[int, list[Event]] = {}
    for e in med_events:
        by_task.setdefault(e.task_id, []).append(e)
    lines = []
    for task_id, evs in by_task.items():
        title = meds[task_id].title
        done_evs = [e for e in evs if e.status == "done" and e.confirmed_at]
        if done_evs:
            last = max(done_evs, key=lambda e: e.confirmed_at)  # type: ignore[arg-type,return-value]
            lines.append(texts.elder_text(lang, "check_item_done", task=title,
                                          time=texts.fmt_time(_local(last.confirmed_at, family))))  # type: ignore[arg-type]
        elif all(e.scheduled_at > now for e in evs):
            lines.append(texts.elder_text(lang, "check_item_later", task=title,
                                          time=texts.fmt_time(_local(evs[0].scheduled_at, family))))
        else:
            first_open = next(e for e in evs if e.scheduled_at <= now)
            lines.append(texts.elder_text(lang, "check_item_open", task=title,
                                          time=texts.fmt_time(_local(first_open.scheduled_at, family))))
    if len(lines) == 1 and done:
        last = max(done, key=lambda e: e.confirmed_at)  # type: ignore[arg-type,return-value]
        return texts.elder_text(lang, "check_done", time=texts.fmt_time(_local(last.confirmed_at, family)))  # type: ignore[arg-type]
    return "\n".join(lines)


def status_answer(family: Family, task: Task | None, tasks: list[Task],
                  events_today: list[Event], now: datetime) -> str:
    """Голосовой вопрос «я это сделала?» во время напоминания или без него."""
    lang = texts.lang_or_default(family.language)
    if task is None or task.type == "med":
        return med_check(family, tasks, events_today, now)
    done = [e for e in events_today if e.task_id == task.id and e.status == "done" and e.confirmed_at]
    if done:
        last = max(done, key=lambda e: e.confirmed_at)  # type: ignore[arg-type,return-value]
        return texts.elder_text(lang, "status_done", time=texts.fmt_time(_local(last.confirmed_at, family)))  # type: ignore[arg-type]
    return texts.elder_text(lang, "status_none")


# ---------------------------------------------------------------- голосовой ответ целиком

Action = Literal["done", "snooze", "none"]
Screen = Literal["done", "snoozed", "reminder", "check", "idle"]


@dataclass
class VoiceResult:
    heard: str | None
    intent: Intent
    action: Action          # что сервер должен записать в events
    screen: Screen          # какое состояние показать на экране пожилого
    answer: str             # текст на экране и для озвучки
    answer_audio_url: str | None
    snooze_until: datetime | None = None


def snooze_delta(family: Family) -> timedelta:
    return timedelta(seconds=DEMO_SNOOZE_SECONDS) if family.demo_mode else timedelta(minutes=SNOOZE_MINUTES)


def decide(intent: Intent, family: Family, event: Event | None, task: Task | None,
           tasks: list[Task], events_today: list[Event], now: datetime) -> VoiceResult:
    """Чистая логика без сети: какое действие и какой ответ. Сервер применяет action."""
    lang = texts.lang_or_default(family.language)
    name = family.elder_name
    if intent == "ask_status":
        return VoiceResult(None, intent, "none", "check",
                           status_answer(family, task, tasks, events_today, now), None)
    if event is None:
        return VoiceResult(None, intent, "none", "idle", texts.elder_text(lang, "unclear"), None)
    if intent == "done":
        return VoiceResult(None, intent, "done", "done",
                           f"{texts.elder_text(lang, 'great', name=name)} "
                           f"{texts.elder_text(lang, 'marked_at', time=texts.fmt_time(_local(now, family)))}",
                           None)
    if intent == "later":
        if event.snooze_count >= MAX_SNOOZES:
            return VoiceResult(None, intent, "none", "reminder", texts.elder_text(lang, "no_snooze"), None)
        delta = snooze_delta(family)
        n = max(1, round(delta.total_seconds() / 60))
        return VoiceResult(None, intent, "snooze", "snoozed",
                           texts.elder_text(lang, "snoozed", n=n), None, now + delta)
    if intent == "no":
        hint = (task.hint if task else "").strip()
        if hint:
            hint = hint[0].upper() + hint[1:] + ("" if hint[-1] in ".!?" else ".")
            return VoiceResult(None, intent, "none", "reminder", texts.elder_text(lang, "no", hint=hint), None)
        return VoiceResult(None, intent, "none", "reminder", texts.elder_text(lang, "no_plain"), None)
    return VoiceResult(None, "unclear", "none", "reminder", texts.elder_text(lang, "unclear"), None)


async def handle_voice(family: Family, audio: bytes, filename: str, event: Event | None,
                       task: Task | None, tasks: list[Task], events_today: list[Event],
                       now: datetime, speak: bool = True) -> VoiceResult:
    """POST /api/elder/{token}/voice. Распознать, понять, решить, озвучить ответ.

    Если распознавание недоступно: intent=unclear, экран просит нажать «Готово».
    Ответ озвучивается с коротким таймаутом; не успели — экран скажет голосом браузера.
    """
    lang = texts.lang_or_default(family.language)
    heard = await transcribe(audio, filename, lang)
    intent: Intent = await understand_reply(heard, task.title if task else None) if heard else "unclear"
    result = decide(intent, family, event, task, tasks, events_today, now)
    result.heard = heard
    if speak:
        result.answer_audio_url = await synthesize_to_media(result.answer.replace("\n", ". "), lang, timeout=8,
                                                             voice=family.voice)
    return result


# ---------------------------------------------------------------- карточка «Кто это?»

CARD_SYSTEM = """Write the short phrase for a "Who is this?" photo card shown to an elderly person with memory problems.
Language: {lang_name}. Format: "<Name>, <relation to the elderly person, addressed to them>. <one short fact>."
At most 10 words. Polite forms (сіз / вы / siz / you). Do not change the name. No emoji.
Examples: kk «Айгүл, сіздің қызыңыз. Астанада тұрады.» ru «Айгуль, ваша дочь. Живёт в Астане.»"""

CARD_SCHEMA = strict_object({"phrase": {"type": "string"}})


async def suggest_card_phrase(name: str, relation: str, about: str | None, lang: str) -> str:
    """Предложение фразы для карточки; родственник правит её вручную."""
    lang = texts.lang_or_default(lang)
    fb = texts.card_phrase_template(name, relation, about, lang)

    async def run() -> str:
        data = await structured(
            name="card_phrase", schema=CARD_SCHEMA,
            system=CARD_SYSTEM.format(lang_name=texts.LANG_NAME[lang]),
            input=f"Name: {name}\nRelation: {relation}\nFact: {about or '-'}", timeout=12,
        )
        p = data["phrase"].strip()
        return p if phrase_is_safe(p) and name.split()[0] in p else fb

    result, _ = await with_fallback("card_phrase", run, lambda: fb)
    return result
