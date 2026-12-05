"""Тексты агентов и экрана пожилого на 4 языках.

Источник: «Структура и контент», разделы 3 и 7. Казахские шаблоны строим так,
чтобы имя и время стояли без падежных окончаний («Қоңырау: Айгүл»).
Русские фразы для пожилого на «вы» или безличные: пол не нужен.
Надписи кнопок здесь не лежат: они во frontend/src/i18n/*.json.
"""

from __future__ import annotations

from datetime import datetime, time

LANGS = ("kk", "ru", "tr", "en")
UI_LANGS = ("kk", "ru")

LANG_NAME = {"kk": "Kazakh", "ru": "Russian", "tr": "Turkish", "en": "English"}


def lang_or_default(lang: str | None, default: str = "kk") -> str:
    return lang if lang in LANGS else default


def fmt_time(value: time | datetime | str) -> str:
    """9:05, 21:00. Для фраз пожилому и подтверждений: без ведущего нуля."""
    if isinstance(value, str):
        h, m = value.split(":")[:2]
        return f"{int(h)}:{int(m):02d}"
    return f"{value.hour}:{value.minute:02d}"


def fmt_hhmm(value: time | datetime | str) -> str:
    """09:00. Для списков расписания."""
    if isinstance(value, str):
        h, m = value.split(":")[:2]
        return f"{int(h):02d}:{int(m):02d}"
    return f"{value.hour:02d}:{value.minute:02d}"


# --- Календарь (словарь раздела 8: Intl для kk на телефонах бывает неверным) ---

WEEKDAY = {
    "kk": ["Дүйсенбі", "Сейсенбі", "Сәрсенбі", "Бейсенбі", "Жұма", "Сенбі", "Жексенбі"],
    "ru": ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"],
    "tr": ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"],
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
}
WEEKDAY_SHORT = {
    "kk": ["Дс", "Сс", "Ср", "Бс", "Жм", "Сб", "Жс"],
    "ru": ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"],
    "tr": ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"],
    "en": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
}
MONTH = {
    "kk": ["қаңтар", "ақпан", "наурыз", "сәуір", "мамыр", "маусым", "шілде", "тамыз",
           "қыркүйек", "қазан", "қараша", "желтоқсан"],
    "ru": ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа",
           "сентября", "октября", "ноября", "декабря"],
    "tr": ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos",
           "Eylül", "Ekim", "Kasım", "Aralık"],
    "en": ["January", "February", "March", "April", "May", "June", "July", "August",
           "September", "October", "November", "December"],
}
PART_OF_DAY = {
    "kk": {"morning": "Таң", "day": "Күндіз", "evening": "Кеш", "night": "Түн"},
    "ru": {"morning": "Утро", "day": "День", "evening": "Вечер", "night": "Ночь"},
    "tr": {"morning": "Sabah", "day": "Öğle", "evening": "Akşam", "night": "Gece"},
    "en": {"morning": "Morning", "day": "Afternoon", "evening": "Evening", "night": "Night"},
}


def part_of_day(t: time | datetime) -> str:
    """Утро с 05:00, день с 12:00, вечер с 18:00, ночь с 23:00."""
    h = t.hour
    if 5 <= h < 12:
        return "morning"
    if 12 <= h < 18:
        return "day"
    if 18 <= h < 23:
        return "evening"
    return "night"


def date_line(local: datetime, lang: str, with_part: bool = True) -> str:
    """«Сенбі, 5 желтоқсан · Күндіз» / «Суббота, 5 декабря · День»."""
    lang = lang_or_default(lang)
    wd = WEEKDAY[lang][local.weekday()]
    month = MONTH[lang][local.month - 1]
    if lang in ("kk", "ru"):
        s = f"{wd}, {local.day} {month}"
    elif lang == "tr":
        s = f"{local.day} {month}, {wd}"
    else:
        s = f"{wd}, {month} {local.day}"
    if with_part:
        s += f" · {PART_OF_DAY[lang][part_of_day(local)]}"
    return s


# --- Запасные шаблоны без модели (раздел 7) ---

REMINDER_TEMPLATE = {
    "kk": "{name}, {task} уақыты болды.",
    "ru": "{name}, пора: {task}.",
    "tr": "{name}, {task} zamanı.",
    "en": "{name}, time for: {task}.",
}
SOON_TEMPLATE = {  # предупреждение на экране близкого за 10 и за 5 минут
    "kk": "{name}, {lead} минуттан кейін: {title}.",
    "ru": "{name}, через {lead} минут: {title}.",
    "tr": "{name}, {lead} dakika sonra: {title}.",
    "en": "{name}, in {lead} minutes: {title}.",
}
SOON_LEADS = (10, 5)

REPEAT_TEMPLATE = {
    "kk": "{name}, {task} күтіп тұр.",
    "ru": "{name}, вас ждёт: {task}.",
    "tr": "{name}, {task} sizi bekliyor.",
    "en": "{name}, still waiting: {task}.",
}
HINT_SUFFIX = "{phrase} {hint}"


def template_phrase(lang: str, name: str, task: str, hint: str | None = None,
                    repeat: bool = False) -> str:
    lang = lang_or_default(lang)
    tpl = REPEAT_TEMPLATE if repeat else REMINDER_TEMPLATE
    task_text = task.strip()
    phrase = tpl[lang].format(name=name.strip(), task=_lower_first(task_text, lang))
    hint = (hint or "").strip()
    if hint:
        hint = hint[0].upper() + hint[1:]
        if hint[-1] not in ".!?":
            hint += "."
        phrase = f"{phrase} {hint}"
    return phrase


def _lower_first(s: str, lang: str) -> str:
    # Turkish İ/I lowercases specially; keep proper nouns alone in short titles.
    if not s or (len(s) > 1 and s[1].isupper()):
        return s
    if lang == "tr":
        first = {"İ": "i", "I": "ı"}.get(s[0], s[0].lower())
        return first + s[1:]
    return s[0].lower() + s[1:]


# --- Экран пожилого: ответы (разделы 3.4–3.7) ---

ELDER = {
    "kk": {
        "great": "Жарайсыз, {name}!",
        "marked_at": "Белгіленді · {time}",
        "snoozed": "Жарайды, {n} минуттан кейін еске саламын.",
        "unclear": "Түсіне алмадым. Орындасаңыз, «Дайын» батырмасын басыңыз.",
        "no": "Жарайды. {hint}",
        "no_plain": "Жарайды, күтемін.",
        "check_done": "Иә, дәрі ішілді · {time}.",
        "check_item_done": "{task} — ішілді · {time}",
        "check_item_later": "{task} — әлі уақыты келген жоқ · {time}",
        "check_item_open": "{task} — әзірге белгіленбеген · {time}",
        "check_none": "Әзірге белгіленбеген. Күмәндансаңыз, төмендегі батырмамен қоңырау шалыңыз.",
        "status_done": "Иә, белгіленді · {time}.",
        "status_none": "Әзірге белгіленбеген.",
        "no_snooze": "Кейінге қалдыру мүмкін емес. Орындасаңыз, «Дайын» батырмасын басыңыз.",
    },
    "ru": {
        "great": "Отлично, {name}!",
        "marked_at": "Отмечено в {time}",
        "snoozed": "Хорошо, напомню через {n} минут.",
        "unclear": "Не получилось разобрать. Если уже сделали, нажмите «Готово».",
        "no": "Хорошо. {hint}",
        "no_plain": "Хорошо, я подожду.",
        "check_done": "Да, таблетка выпита в {time}.",
        "check_item_done": "{task} — выпита в {time}",
        "check_item_later": "{task} — ещё не время · {time}",
        "check_item_open": "{task} — пока не отмечено · {time}",
        "check_none": "Пока не отмечено. Если сомневаетесь, позвоните — кнопка ниже.",
        "status_done": "Да, отмечено в {time}.",
        "status_none": "Пока не отмечено.",
        "no_snooze": "Отложить больше нельзя. Если уже сделали, нажмите «Готово».",
    },
    "tr": {
        "great": "Harika, {name}!",
        "marked_at": "İşaretlendi · {time}",
        "snoozed": "Tamam, {n} dakika sonra hatırlatırım.",
        "unclear": "Anlayamadım. Yaptıysanız «Tamam» düğmesine basın.",
        "no": "Tamam. {hint}",
        "no_plain": "Tamam, bekliyorum.",
        "check_done": "Evet, ilaç alındı · {time}.",
        "check_item_done": "{task} — alındı · {time}",
        "check_item_later": "{task} — henüz vakti gelmedi · {time}",
        "check_item_open": "{task} — henüz işaretlenmedi · {time}",
        "check_none": "Henüz işaretlenmedi. Emin değilseniz aşağıdaki düğmeyle arayın.",
        "status_done": "Evet, işaretlendi · {time}.",
        "status_none": "Henüz işaretlenmedi.",
        "no_snooze": "Artık ertelenemez. Yaptıysanız «Tamam» düğmesine basın.",
    },
    "en": {
        "great": "Well done, {name}!",
        "marked_at": "Marked at {time}",
        "snoozed": "Okay, I'll remind you in {n} minutes.",
        "unclear": "I couldn't catch that. If it's done, press «Done».",
        "no": "Okay. {hint}",
        "no_plain": "Okay, I'll wait.",
        "check_done": "Yes, the pill was taken at {time}.",
        "check_item_done": "{task} — taken at {time}",
        "check_item_later": "{task} — not time yet · {time}",
        "check_item_open": "{task} — not marked yet · {time}",
        "check_none": "Not marked yet. If you're unsure, call — the button is below.",
        "status_done": "Yes, marked at {time}.",
        "status_none": "Not marked yet.",
        "no_snooze": "It can't be postponed again. If it's done, press «Done».",
    },
}


def elder_text(lang: str, key: str, **kw: object) -> str:
    return ELDER[lang_or_default(lang)][key].format(**kw)


# --- Кем приходится, обращение к пожилому (раздел 3.8) ---

RELATION = {
    # ключ: (ru, kk)
    "daughter": ("Ваша дочь", "Қызыңыз"),
    "son": ("Ваш сын", "Ұлыңыз"),
    "granddaughter": ("Ваша внучка", "Немереңіз"),
    "grandson": ("Ваш внук", "Немереңіз"),
    "husband": ("Ваш муж", "Күйеуіңіз"),
    "wife": ("Ваша жена", "Әйеліңіз"),
    "sister_older": ("Ваша сестра", "Әпкеңіз"),
    "sister_younger": ("Ваша сестра", "Сіңліңіз"),
    "sister": ("Ваша сестра", "Әпкеңіз"),
    "brother_older": ("Ваш брат", "Ағаңыз"),
    "brother_younger": ("Ваш брат", "Ініңіз"),
    "brother": ("Ваш брат", "Ағаңыз"),
    "neighbor": ("Ваша соседка", "Көршіңіз"),
    "friend": ("Ваша подруга", "Құрбыңыз"),
    "doctor": ("Ваш врач", "Дәрігеріңіз"),
}
RELATION_EN_TR = {
    "daughter": ("your daughter", "kızınız"), "son": ("your son", "oğlunuz"),
    "granddaughter": ("your granddaughter", "torununuz"), "grandson": ("your grandson", "torununuz"),
    "husband": ("your husband", "eşiniz"), "wife": ("your wife", "eşiniz"),
    "sister": ("your sister", "kardeşiniz"), "sister_older": ("your sister", "ablanız"),
    "sister_younger": ("your sister", "kız kardeşiniz"), "brother": ("your brother", "kardeşiniz"),
    "brother_older": ("your brother", "ağabeyiniz"), "brother_younger": ("your brother", "erkek kardeşiniz"),
    "neighbor": ("your neighbour", "komşunuz"), "friend": ("your friend", "arkadaşınız"),
    "doctor": ("your doctor", "doktorunuz"),
}


def relation_label(relation: str, lang: str) -> str | None:
    """Строка «Кем приходится» на карточке: «Қызыңыз», «Ваша дочь»."""
    lang = lang_or_default(lang)
    if relation in RELATION and lang in ("ru", "kk"):
        ru, kk = RELATION[relation]
        return kk if lang == "kk" else ru
    if relation in RELATION_EN_TR:
        en, tr = RELATION_EN_TR[relation]
        return (en if lang == "en" else tr).capitalize()
    return None


def card_phrase_template(name: str, relation: str, about: str | None, lang: str) -> str:
    """«Айгүл, сіздің қызыңыз. Астанада тұрады.» без модели.

    `about` уже на языке пожилого (родственник пишет его сам).
    """
    lang = lang_or_default(lang)
    label = relation_label(relation, lang)
    if label is None:
        first = f"{name}."
    elif lang == "kk":
        first = f"{name}, сіздің {label[0].lower()}{label[1:]}."
    elif lang == "ru":
        first = f"{name}, {label[0].lower()}{label[1:]}."
    else:
        first = f"{name}, {label[0].lower()}{label[1:]}."
    about = (about or "").strip()
    if about:
        about = about[0].upper() + about[1:]
        if about[-1] not in ".!?":
            about += "."
        return f"{first} {about}"
    return first
