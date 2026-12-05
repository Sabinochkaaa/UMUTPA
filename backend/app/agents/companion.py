"""Агент-собеседник на экране близкого. Два режима:

- ask («Сұрақ қойыңыз»): отвечает на повторяющиеся вопросы — «какой сегодня день?», «когда придёт Айгүл?»,
  «я пила таблетку?». Только по фактам семьи (расписание, что сделано, карточки людей, заметки «О себе»).
  Нет ответа в фактах — честно «не знаю» и предлагает позвонить родным. Никогда не выдумывает.
- talk («Әңгімелесейік»): разговор по воспоминаниям из альбома «О себе» — один тёплый вопрос за раз.
  Не спорит и не поправляет: человеку с деменцией важнее спокойствие, чем точность.

В обоих режимах агент замечает тревогу («мне страшно», «я одна», «где я») — тогда семья получает сообщение.
Ни медицинских советов, ни доз, ни слов «вы забыли», «вы уже спрашивали».
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Literal

from ..services.openai_client import data_field, strict_object, structured, with_fallback
from . import texts

Mode = Literal["ask", "talk"]
TOPICS = ("time", "day", "schedule", "medicine", "person", "self", "memory", "health", "place", "other")


@dataclass
class Facts:
    """Что агент знает. Собирает сервер из БД: всё — на языке близкого, уже в его поясе."""
    now: str                                   # «Monday 7 December 2026, 10:05, morning»
    today: list[dict] = field(default_factory=list)      # {"time": "09:00", "title": ..., "status": done/…}
    people: list[dict] = field(default_factory=list)     # {"name", "relation", "about"}
    memories: list[dict] = field(default_factory=list)   # {"id", "album", "title", "year", "text"}
    call: str = ""                                       # кому звонить: «Айгүл»
    address: str = ""                                    # адрес дома, если семья его указала

    def to_json(self) -> str:
        return json.dumps({k: v for k, v in self.__dict__.items() if v}, ensure_ascii=False)


@dataclass
class Reply:
    answer: str
    known: bool = True          # ответ опирается на факты; False — честное «не знаю»
    topic: str = "other"
    distress: bool = False      # тревога, страх, одиночество, «где я» — сообщить семье
    memory_id: int | None = None
    ai: bool = True
    lost: bool = False          # «где я», «заблудилась» — экран покажет кнопку «Мен адасып қалдым»


COMMON = """You speak with an elderly person with memory problems, through their phone screen and voice.
Language: {lang_name}. Address them as "{name}" (polite: сіз / вы / siz). Their gender is unknown: in Russian
avoid gendered past tense. At most {max_sentences} short sentences, simple words, warm and calm.
Never say "you forgot", "you already asked", "don't you remember", never mention dementia or illness.
Never give medical advice, doses, diagnoses or tell them to take or skip medicine; for health worries say
to call {call} or a doctor. If they feel scared, lonely, lost, in pain, or say they want to go "home" while at
home — be reassuring, and set distress true. If it sounds like an emergency (fell, chest pain, can't breathe),
tell them to call 103 or 112 right away and set distress true.
If they ask where they are or say they are lost: never say "I don't know where you are". Calmly say their
family has been told, and ask them to press the big "{lost_button}" button below: it shows a person nearby their
name, home address and family phones. topic: place, distress: true.
FACTS (JSON) are the only truth you know about their day, family and life. Never invent names, times,
events or places that are not in FACTS."""

ASK_SYSTEM = COMMON + """

Mode: they asked a question. Answer it from FACTS.
- Time/day/date questions: answer from "now".
- "Did I take / do ...?": answer from "today" statuses (done = yes, with the time if given; otherwise not yet,
  and the scheduled time). Never say a task is done if FACTS do not say done. If they ask you to say or mark
  something as done, kindly tell the real status from FACTS instead (e.g. "not yet, it is at 21:00").
- "When is ... coming / what's next": from "today". People: from "people" (name, relation, about).
- About themselves or their past: from "memories".
- If FACTS do not contain the answer: set known false and say kindly that you don't know and that they can
  call {call}. Do not guess.
topic: one of time, day, schedule, medicine, person, self, memory, health, place, other.
memory_id: id of the memory you used, or 0."""

TALK_SYSTEM = COMMON + """

Mode: a gentle conversation about their life (reminiscence), based on "memories" in FACTS. Focus memory:
{focus}. If "said" is empty, start: mention one warm detail of the focus memory and ask ONE simple open question
about it. Otherwise react warmly to what they said (agree, never correct or contradict them, even if it
differs from FACTS), then ask ONE simple follow-up question about the same memory or a related happy topic.
Do not quiz them ("do you remember...?"); ask about feelings and stories ("what was it like...?").
known: true. topic: memory (or health/place if they raised it). memory_id: the memory you talked about, or 0."""

SCHEMA = strict_object({
    "answer": {"type": "string"},
    "known": {"type": "boolean"},
    "topic": {"type": "string", "enum": list(TOPICS)},
    "distress": {"type": "boolean"},
    "memory_id": {"type": "integer"},
})

# ---------------------------------------------------------------- без модели: время, день и тревога

_DISTRESS = [r"қорқ", r"жалғыз", r"адасып", r"ауырып", r"көмек",
             r"страшно", r"боюсь", r"я одна\b", r"я один\b", r"одиноко", r"где я", r"потерял", r"болит", r"помогите",
             r"korkuyorum", r"yalnız", r"neredeyim", r"yardım", r"\bscared\b", r"\balone\b", r"where am i", r"help me",
             r"\bhurts?\b"]
_LOST = [r"адас", r"қайдамын", r"қай жердемін", r"үйімді таба алмай", r"где я\b", r"заблудил", r"потерял(а|ась|ся)",
         r"не знаю,? где", r"не могу найти дом", r"neredeyim", r"kayboldum", r"where am i", r"\bi'?m lost\b",
         r"\bi am lost\b"]
LOST_BUTTON = {"kk": "Мен адасып қалдым", "ru": "Не знаю, где я", "tr": "Kayboldum", "en": "I'm lost"}
_TIME = [r"сағат неше", r"уақыт", r"который час", r"сколько времени", r"saat kaç", r"what time"]
_DAY = [r"қай күн", r"бүгін қандай күн", r"какой (сегодня )?день", r"какое (сегодня )?число", r"bugün günlerden",
        r"hangi gün", r"what day", r"what.*date"]

SORRY = {
    "kk": "{name}, мен мұны білмеймін. {call} қоңырау шалайық.",
    "ru": "{name}, этого я не знаю. Давайте позвоним: {call}.",
    "tr": "{name}, bunu bilmiyorum. {call} arayalım.",
    "en": "{name}, I don't know that. Let's call {call}.",
}
CALM = {
    "kk": "{name}, бәрі жақсы, мен осындамын. Отбасыңызға хабар берейін.",
    "ru": "{name}, всё хорошо, я рядом. Я сообщу вашим родным.",
    "tr": "{name}, her şey yolunda, buradayım. Ailenize haber vereceğim.",
    "en": "{name}, everything is all right, I'm here. I'll let your family know.",
}
NOW = {"kk": "{name}, қазір {now}.", "ru": "{name}, сейчас {now}.", "tr": "{name}, şimdi {now}.",
       "en": "{name}, it is {now}."}
LOST = {
    "kk": "{name}, қорықпаңыз, отбасыңызға хабар бердім. Төмендегі «{button}» батырмасын басыңыз — "
          "жаныңыздағы адам үйге жол табуға көмектеседі.",
    "ru": "{name}, не бойтесь, я уже сообщил вашим родным. Нажмите большую кнопку «{button}» ниже — "
          "человек рядом поможет найти дорогу домой.",
    "tr": "{name}, korkmayın, ailenize haber verdim. Aşağıdaki «{button}» düğmesine basın, yanınızdaki kişi "
          "eve dönmenize yardım edecek.",
    "en": "{name}, don't worry, I've told your family. Press the big \"{button}\" button below: a person nearby "
          "will help you get home.",
}
OPENER = {
    "kk": "{name}, мына естелік туралы әңгімелесейік: {title}. Ол кезде қандай едіңіз?",
    "ru": "{name}, давайте вспомним: {title}. Каким было то время?",
    "tr": "{name}, şunu hatırlayalım: {title}. O zamanlar nasıldı?",
    "en": "{name}, let's talk about this: {title}. What was it like?",
}


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower().replace("ё", "е")).strip()


def is_distress(text: str) -> bool:
    s = _norm(text)
    return any(re.search(p, s) for p in _DISTRESS)


def is_lost(text: str) -> bool:
    s = _norm(text)
    return any(re.search(p, s) for p in _LOST)


def fallback(mode: Mode, lang: str, name: str, said: str, facts: Facts, focus: dict | None) -> Reply:
    """Без модели (нет ключа или сбой): честные шаблоны, ничего не выдумываем."""
    call = facts.call or "—"
    s = _norm(said)
    if is_lost(said):
        return Reply(LOST[lang].format(name=name, button=LOST_BUTTON[lang]), True, "place", True, ai=False, lost=True)
    if is_distress(said):
        return Reply(CALM[lang].format(name=name), True, "other", True, ai=False)
    if mode == "talk":
        title = (focus or {}).get("title") or (focus or {}).get("album") or ""
        if title:
            return Reply(OPENER[lang].format(name=name, title=title), True, "memory", False,
                         (focus or {}).get("id"), ai=False)
        return Reply(SORRY[lang].format(name=name, call=call), False, "other", False, ai=False)
    if any(re.search(p, s) for p in _TIME + _DAY):
        return Reply(NOW[lang].format(name=name, now=facts.now), True, "time", False, ai=False)
    return Reply(SORRY[lang].format(name=name, call=call), False, "other", False, ai=False)


async def respond(mode: Mode, *, language: str, elder_name: str, said: str, facts: Facts,
                  history: list[dict] | None = None, focus: dict | None = None) -> Reply:
    lang = texts.lang_or_default(language)
    name = data_field(elder_name, 60)
    call = data_field(facts.call, 40) or {"kk": "туыстарыңызға", "ru": "родным", "tr": "ailenize",
                                          "en": "your family"}[lang]
    said = said.strip()[:400]
    if mode == "ask" and not said:
        raise ValueError("empty question")
    system = (ASK_SYSTEM if mode == "ask" else TALK_SYSTEM).format(
        lang_name=texts.LANG_NAME[lang], name=name, call=call, max_sentences=2 if mode == "ask" else 3,
        lost_button=LOST_BUTTON[lang],
        focus=json.dumps(focus or {}, ensure_ascii=False))
    turns = [{"who": h.get("who", ""), "text": str(h.get("text", ""))[:300]} for h in (history or [])[-6:]]
    payload = json.dumps({"FACTS": json.loads(facts.to_json()), "conversation": turns, "said": said},
                         ensure_ascii=False)
    known_ids = {int(x["id"]) for x in facts.memories if x.get("id")}

    async def run() -> Reply:
        data = await structured(name=f"companion_{mode}", schema=SCHEMA, system=system, input=payload, timeout=15)
        answer = " ".join(data["answer"].split())[:500]
        if not answer:
            raise ValueError("empty answer")
        mid = data["memory_id"] if data["memory_id"] in known_ids else None
        topic = data["topic"] if data["topic"] in TOPICS else "other"
        # тревогу и «где я» ловим и сами: модель могла пропустить
        lost = is_lost(said) or (topic == "place" and bool(data["distress"]))
        return Reply(answer, bool(data["known"]), topic, bool(data["distress"]) or is_distress(said) or lost, mid,
                     lost=lost)

    result, _ = await with_fallback(f"companion_{mode}", run,
                                    lambda: fallback(mode, lang, name, said, facts, focus))
    return result
