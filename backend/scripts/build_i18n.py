"""Собирает frontend/src/i18n/kk.json и ru.json из одной таблицы, чтобы ключи
не разъезжались. Тексты из «Структуры и контента», разделы 3, 4, 8, 9.

python -m scripts.build_i18n   (из папки backend)

vue-i18n: параметры {name}; символ | означает множественное число, @ — ссылку,
поэтому их в текстах нет. Казахские тексты проверить носителю перед демо.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.agents import texts

# ключ: (ru, kk)
D: dict[str, tuple[str, str]] = {
    # common
    "common.ok": ("Хорошо", "Жақсы"), "common.save": ("Сохранить", "Сақтау"),
    "common.cancel": ("Отмена", "Болдырмау"), "common.delete": ("Удалить", "Жою"),
    "common.edit": ("Изменить", "Өзгерту"), "common.listen": ("Послушать", "Тыңдау"),
    "common.back": ("Назад", "Артқа"), "common.close": ("Закрыть", "Жабу"),
    "common.retry": ("Повторить", "Қайталау"), "common.saved": ("Сохранено", "Сақталды"),
    "common.loading": ("Загрузка…", "Жүктелуде…"), "common.copy": ("Скопировать", "Көшіру"),
    "common.copied": ("Скопировано", "Көшірілді"), "common.other": ("Другое", "Басқа"),
    "greet.morning": ("Доброе утро", "Қайырлы таң"), "greet.day": ("Добрый день", "Қайырлы күн"),
    "greet.evening": ("Добрый вечер", "Қайырлы кеш"), "greet.night": ("Доброй ночи", "Қайырлы түн"),
    "nav.today": ("Сегодня", "Бүгін"), "nav.schedule": ("Расписание", "Кесте"),
    "nav.people": ("Близкие", "Жақындар"), "nav.report": ("Отчёт", "Есеп"),
    "nav.family": ("Семья", "Отбасы"), "nav.add": ("Добавить задачи", "Тапсырма қосу"),
    "status.pending": ("Ожидает", "Күтуде"), "status.reminded": ("Напомнили", "Еске салынды"),
    "status.done": ("Сделано", "Орындалды"), "status.snoozed": ("Отложено", "Кейінге қалдырылды"),
    "status.missed": ("Пропущено", "Өткізіп алынды"),
    "phone.online": ("На связи · {ago}", "Байланыста · {ago}"),
    "phone.offline": ("Нет связи · последний сигнал {time}", "Байланыс жоқ · соңғы сигнал {time}"),
    "phone.never": ("Экран ещё не открывали", "Экран әлі ашылмаған"),
    "ago.now": ("только что", "жаңа ғана"), "ago.min": ("{n} мин назад", "{n} мин бұрын"),
    "type.med": ("Лекарство", "Дәрі"), "type.meeting": ("Встреча", "Кездесу"), "type.task": ("Дело", "Іс"),
    "filter.all": ("Все", "Барлығы"), "filter.med": ("Лекарства", "Дәрілер"),
    "filter.meeting": ("Встречи", "Кездесулер"), "filter.task": ("Дела", "Істер"),
    "repeat.daily": ("Каждый день", "Күн сайын"), "repeat.weekdays": ("По будням", "Жұмыс күндері"),
    "repeat.days": ("По дням недели", "Апта күндері бойынша"), "repeat.once": ("Один раз", "Бір рет"),
    "task.urgent": ("Срочно", "Шұғыл"), "task.urgent_lower": ("срочно", "шұғыл"),
    "action.remind_now": ("Напомнить сейчас", "Қазір еске салу"), "action.parse": ("Разобрать", "Талдау"),
    "action.confirm": ("Подтвердить", "Растау"), "action.ill_call": ("Я позвоню", "Өзім хабарласамын"),
    "action.already_done": ("Уже сделано", "Орындалып қойды"), "action.snooze": ("Отложить", "Кейінге қалдыру"),
    "action.open_tg": ("Открыть в Telegram", "Telegram-да ашу"), "action.invite": ("Пригласить", "Шақыру"),
    "action.copy_link": ("Скопировать ссылку", "Сілтемені көшіру"), "action.record": ("Записать", "Жазу"),
    "action.stop": ("Стоп", "Тоқтату"), "action.rerecord": ("Перезаписать", "Қайта жазу"),
    "action.add_more": ("Добавить ещё", "Тағы қосу"), "action.go_home": ("На главную", "Басты бетке"),
    "error.network": ("Нет соединения. Проверьте интернет и попробуйте ещё раз.",
                      "Байланыс жоқ. Интернетті тексеріп, қайталап көріңіз."),
    "error.save": ("Не получилось сохранить. Нажмите ещё раз.", "Сақтау мүмкін болмады. Қайта басыңыз."),
    "error.agent": ("Агент сейчас недоступен. Попробуйте через минуту.",
                    "Агент қазір қолжетімсіз. Бір минуттан кейін қайталаңыз."),
    "error.mic": ("Нет доступа к микрофону. Разрешите его в настройках или нажмите «Готово».",
                  "Микрофонға рұқсат жоқ. Баптауларда рұқсат беріңіз немесе «Дайын» батырмасын басыңыз."),
    # login / link / new
    "login.title": ("Забота о близком — в одном месте", "Жақынға қамқорлық — бір жерде"),
    "login.subtitle": ("Напомним голосом, проверим и сообщим семье, если что-то пропущено.",
                       "Дауыспен еске саламыз, тексереміз және бірдеңе өткізіп алынса, отбасыңызға хабарлаймыз."),
    "login.code": ("Код семьи", "Отбасы коды"), "login.enter": ("Войти", "Кіру"),
    "login.new_family": ("Создать новую семью", "Жаңа отбасы құру"),
    "login.bad_code": ("Код не найден. Проверьте буквы и цифры.", "Код табылмады. Әріптер мен сандарды тексеріңіз."),
    "link.hello": ("Здравствуйте, {name}!", "Сәлеметсіз бе, {name}!"),
    "link.text": ("Введите код семьи один раз — дальше вход будет автоматическим.",
                  "Отбасы кодын бір рет енгізіңіз — кейін автоматты түрде кіресіз."),
    "link.who": ("Кем вы приходитесь?", "Сіз оған кім боласыз?"),
    "link.roles.daughter": ("Дочь", "Қызы"), "link.roles.son": ("Сын", "Ұлы"),
    "link.roles.grandchild": ("Внук или внучка", "Немересі"), "link.roles.other": ("Другое", "Басқа"),
    "link.submit": ("Привязать", "Байланыстыру"),
    "new.elder_name": ("Как обращаться к близкому человеку?", "Жақыныңызға қалай жүгінеміз?"),
    "new.elder_hint": ("Так к нему будет обращаться голос. Например: «Сәуле апа», «Мама», «Нина Петровна».",
                       "Дауыс оған осылай жүгінеді. Мысалы: «Сәуле апа», «Апа», «Нина Петровна»."),
    "new.lang": ("На каком языке с ним говорить?", "Онымен қай тілде сөйлесеміз?"),
    "new.your_name": ("Ваше имя", "Сіздің атыңыз"), "new.role": ("Кем вы приходитесь?", "Сіз оған кім боласыз?"),
    "new.create": ("Создать", "Құру"), "new.done": ("Семья создана!", "Отбасы құрылды!"),
    "new.code": ("Код семьи: {code}", "Отбасы коды: {code}"),
    "new.invite": ("Пригласить родственника", "Туысты шақыру"),
    "new.elder_link": ("Ссылка для телефона {name}", "Телефонға арналған сілтеме: {name}"),
    # today
    "today.summary": ("Сегодня: {n} дел · {m} сделано", "Бүгін: {n} іс · {m} орындалды"),
    "today.missed": ("Пропущено: {task} · {time}", "Өткізіп алынды: {task} · {time}"),
    "today.next": ("Следующее", "Келесі"), "today.plan": ("План на день", "Күн жоспары"),
    "today.tile_clean": ("{n} / 7 · дней без пропусков", "{n} / 7 · өткізусіз күн"),
    "today.tile_missed": ("{n} · пропущено за неделю", "{n} · аптада өткізіп алынды"),
    "today.empty_title": ("Расписание пока пустое", "Кесте әзірге бос"),
    "today.empty_text": ("Расскажите своими словами, что нужно делать, — агент сам составит расписание.",
                         "Не істеу керек екенін өз сөзіңізбен айтыңыз — агент кестені өзі құрады."),
    # add
    "add.title": ("Что нужно делать?", "Не істеу керек?"),
    "add.subtitle": ("Пишите как удобно: на казахском, русском, турецком или английском.",
                     "Қалай ыңғайлы, солай жазыңыз: қазақша, орысша, түрікше немесе ағылшынша."),
    "add.placeholder": ("Например: маме каждый день в 9:00 — таблетка от давления, белая коробка на кухне. В среду, 15:00 — терапевт.",
                        "Мысалы: анама күн сайын таңертең 9:00 — қысым дәрісі, ақ қорап асүйде. Сәрсенбі, 15:00 — терапевт."),
    "add.chips.daily_med": ("Лекарство каждый день", "Күнделікті дәрі"),
    "add.chips.doctor": ("Визит к врачу", "Дәрігерге бару"), "add.chips.walk": ("Прогулка", "Серуен"),
    "add.photo": ("Фото рецепта", "Рецепт суреті"), "add.voice": ("Голосом", "Дауыспен"),
    "add.reading": ("Агент читает…", "Агент оқып жатыр…"), "add.manual": ("Заполнить вручную", "Қолмен толтыру"),
    "add.agent_down": ("Агент сейчас недоступен. Попробуйте через минуту или заполните вручную.",
                       "Агент қазір қолжетімсіз. Бір минуттан кейін қайталаңыз немесе қолмен толтырыңыз."),
    # draft
    "draft.title": ("Всё ли верно?", "Бәрі дұрыс па?"),
    "draft.subtitle": ("Ничего не попадёт в расписание, пока вы не подтвердите.",
                       "Сіз растамайынша, кестеге ештеңе түспейді."),
    "draft.hint": ("Подсказка: {text}", "Кеңес: {text}"), "draft.hears": ("{name} услышит:", "{name} естиді:"),
    "draft.unsure": ("Агент не уверен — проверьте", "Агент сенімді емес — тексеріңіз"),
    "draft.asks": ("Агент спрашивает:", "Агент сұрайды:"), "draft.other_time": ("Другое время", "Басқа уақыт"),
    "draft.remove": ("Убрать", "Алып тастау"), "draft.confirm_n": ("Подтвердить · {n}", "Растау · {n}"),
    "draft.reject": ("Отменить", "Бас тарту"),
    "saved.title": ("Расписание сохранено!", "Кесте сақталды!"),
    "saved.first": ("Первое напоминание: {when}, {time}", "Алғашқы еске салу: {when}, {time}"),
    "saved.today": ("сегодня", "бүгін"), "saved.tomorrow": ("завтра", "ертең"),
    # schedule
    "schedule.day": ("День", "Күн"), "schedule.week": ("Неделя", "Апта"),
    "schedule.empty_day": ("В этот день задач нет", "Бұл күні тапсырма жоқ"),
    # task
    "task.type": ("Тип", "Түрі"), "task.name": ("Название", "Атауы"), "task.time": ("Время", "Уақыты"),
    "task.repeat": ("Повтор", "Қайталау"),
    "task.urgent_hint": ("Напоминаем чаще, семье сообщаем через 15 минут",
                         "Жиірек еске саламыз, отбасыңызға 15 минуттан кейін хабарлаймыз"),
    "task.hint": ("Подсказка", "Кеңес"),
    "task.photo": ("Сфотографируйте коробку или место", "Қорапты не орнын суретке түсіріңіз"),
    "task.phrase": ("Фраза напоминания", "Еске салу сөзі"), "task.rephrase": ("Составить заново", "Қайта құрастыру"),
    "task.active": ("Напоминать", "Еске салу"), "task.history": ("Последние 7 дней", "Соңғы 7 күн"),
    "task.delete": ("Удалить задачу", "Тапсырманы жою"),
    "task.delete_confirm": ("Удалить «{task}»? Напоминания прекратятся.", "«{task}» жойылсын ба? Еске салулар тоқтайды."),
    # people
    "people.subtitle": ("{name} видит эти карточки в разделе «Кто это?»",
                        "{name} бұл карточкаларды «Бұл кім?» бөлімінен көреді."),
    "people.voice_recorded": ("Голос записан", "Дауыс жазылған"), "people.tts": ("Озвучка", "Дыбыстау"),
    "people.add": ("Добавить человека", "Адам қосу"),
    "people.empty": ("Добавьте 3–5 самых близких людей. Узнавать помогают фото и знакомый голос.",
                     "Ең жақын 3–5 адамды қосыңыз. Таныс бет пен дауыс тануға көмектеседі."),
    "card.photo": ("Фото", "Сурет"), "card.upload": ("Загрузить", "Жүктеу"), "card.name": ("Имя", "Аты"),
    "card.relation": ("Кем приходится", "Кім болады"), "card.phrase": ("Фраза для «Кто это?»", "«Бұл кім?» сөзі"),
    "card.voice": ("Запишите фразу своим голосом", "Сөзді өз дауысыңызбен жазыңыз"),
    "card.bot_hint": ("Или отправьте боту голосовое с подписью «{name}»",
                      "Немесе ботқа «{name}» деген жазуы бар дауыстық хабар жіберіңіз"),
    "relation.daughter": ("Дочь", "Қызы"), "relation.son": ("Сын", "Ұлы"),
    "relation.granddaughter": ("Внучка", "Немересі"), "relation.grandson": ("Внук", "Немересі"),
    "relation.husband": ("Муж", "Күйеуі"), "relation.wife": ("Жена", "Әйелі"),
    "relation.sister": ("Сестра", "Әпкесі"), "relation.brother": ("Брат", "Ағасы"),
    "relation.neighbor": ("Соседка", "Көршісі"), "relation.friend": ("Подруга", "Құрбысы"),
    "relation.doctor": ("Врач", "Дәрігері"), "relation.other": ("Другое", "Басқа"),
    # report
    "report.ring": ("{m} / {n} · сделано", "{m} / {n} · орындалды"),
    "report.summary": ("Вывод агента", "Агенттің қорытындысы"),
    "report.disclaimer": ("Это наблюдение, а не медицинский совет.", "Бұл бақылау ғана, медициналық кеңес емес."),
    "report.by.button": ("кнопкой", "батырмамен"), "report.by.voice": ("голосом", "дауыспен"),
    "report.by.relative": ("отметил родственник", "туысы белгіледі"),
    "report.notified": ("сообщили: {names}", "хабарланды: {names}"),
    "report.send": ("Отправить в семейный чат", "Отбасылық чатқа жіберу"),
    "report.agent_down": ("Вывод появится, когда агент будет доступен.", "Агент қолжетімді болғанда қорытынды шығады."),
    # family
    "family.elder": ("Близкий", "Жақын"), "family.name": ("Имя", "Аты"),
    "family.lang": ("Язык напоминаний", "Еске салу тілі"), "family.notes": ("Заметки", "Ескертпелер"),
    "family.notes_examples": ("плохо слышит · говорить медленно · зовём «апа»",
                              "нашар естиді · баяу сөйлеу · «апа» деп атаймыз"),
    "family.phone_link": ("Ссылка для телефона", "Телефонға арналған сілтеме"), "family.qr": ("QR-код", "QR-код"),
    "family.howto": ("1. Откройте ссылку на его телефоне. 2. Добавьте на экран «Домой». 3. Каждое утро нажимайте «Начать день».",
                     "1. Сілтемені оның телефонында ашыңыз. 2. Басты экранға қосыңыз. 3. Әр таңертең «Күнді бастау» батырмасын басыңыз."),
    "family.relatives": ("Родственники", "Туыстар"), "family.order": ("Порядок оповещения", "Хабарлау реті"),
    "family.tg_on": ("Telegram подключён", "Telegram қосылған"),
    "family.ui_lang": ("Язык интерфейса", "Интерфейс тілі"), "family.advanced": ("Дополнительно", "Қосымша"),
    "family.miss_med": ("Срок для лекарств", "Дәрі үшін күту уақыты"),
    "family.miss_other": ("Срок для остальных дел", "Басқа істер үшін күту уақыты"),
    "family.offline_after": ("«Нет связи» через", "«Байланыс жоқ» деп санау"),
    "family.tz": ("Часовой пояс", "Уақыт белдеуі"),
    "family.demo": ("Демо-режим: пропуск через 20 секунд", "Демо режимі: 20 секундтан кейін өткізілді деп санау"),
    "family.logout": ("Выйти", "Шығу"), "family.minutes": ("{n} мин", "{n} мин"),
    # elder (экран пожилого: язык пожилого, kk/ru; tr/en — в app/agents/texts.py)
    "elder.start": ("Начать день", "Күнді бастау"),
    "elder.start_hint": ("Нажмите один раз утром. Экран будет включён весь день.",
                         "Таңертең бір рет басыңыз. Экран күні бойы қосулы тұрады."),
    "elder.greet": ("{greet}, {name}!", "{greet}, {name}!"),
    "elder.rest": ("Сейчас можно отдохнуть", "Қазір демалыңыз"),
    "elder.next": ("Дальше: {time} — {task}", "Келесі: {time} — {task}"),
    "elder.all_done": ("На сегодня всё. Хорошего вечера!", "Бүгінге бәрі осы. Кешіңіз жақсы өтсін!"),
    "elder.done_today": ("Сегодня сделано", "Бүгін орындалды"),
    "elder.done_row": ("✓ {task} · {time}", "✓ {task} · {time}"),
    "elder.snoozed_row": ("{task} · отложено до {time}", "{task} · кейінге қалдырылды · {time}"),
    "elder.done": ("Готово", "Дайын"), "elder.again": ("Ещё раз", "Қайта тыңдау"),
    "elder.answer_voice": ("Ответить голосом", "Жауап айту"),
    "elder.listening": ("Слушаю…", "Тыңдап тұрмын…"),
    "elder.say_hint": ("Скажите «да» или «позже»", "«Иә» немесе «кейін» деп айтыңыз"),
    "elder.processing": ("Секунду…", "Бір сәт…"),
    "elder.unclear": ("Не получилось разобрать. Если уже сделали, нажмите «Готово».",
                      "Түсіне алмадым. Орындасаңыз, «Дайын» батырмасын басыңыз."),
    "elder.great": ("Отлично, {name}!", "Жарайсыз, {name}!"),
    "elder.marked_at": ("Отмечено в {time}", "Белгіленді · {time}"),
    "elder.snoozed": ("Хорошо, напомню через {n} минут", "Жарайды, {n} минуттан кейін еске саламын"),
    "elder.check_med": ("Таблетка выпита?", "Дәрі ішілді ме?"),
    "elder.who": ("Кто это?", "Бұл кім?"), "elder.call": ("Позвонить: {name}", "Қоңырау: {name}"),
    "elder.home": ("На главную", "Басты бет"), "elder.prev": ("Назад", "Алдыңғы"),
    "elder.next_card": ("Дальше", "Келесі"), "elder.counter": ("{i} / {n}", "{i} / {n}"),
    "elder.tap_to_listen": ("Нажмите, чтобы послушать", "Тыңдау үшін басыңыз"),
    "elder.no_internet": ("Нет интернета", "Интернет жоқ"),
    "elder.bad_link": ("Ссылка не работает. Попросите родственника прислать новую.",
                       "Сілтеме жұмыс істемейді. Туыстарыңыздан жаңасын сұраңыз."),
    "elder.no_mic": ("Нет доступа к микрофону. Нажмите «Готово».", "Микрофонға рұқсат жоқ. «Дайын» батырмасын басыңыз."),
    "elder.sos": ("Нужна помощь", "Көмек керек"),
    "elder.sos_sent": ("Семья уже знает. Скоро вам позвонят.", "Отбасыңыз біледі. Жақында қоңырау шалады."),
    "landing.lang_switch": ("Қаз · Рус", "Қаз · Рус"),
}


def nest(flat: dict[str, str]) -> dict:
    out: dict = {}
    for key, val in flat.items():
        node = out
        *path, last = key.split(".")
        for p in path:
            node = node.setdefault(p, {})
        node[last] = val
    return out


def extras() -> dict[str, tuple[str, str]]:
    """Дополнительные строки экранов: scripts/i18n_extra_*.py с EXTRA = {ключ: (ru, kk)}."""
    import importlib.util
    out: dict[str, tuple[str, str]] = {}
    for f in sorted(Path(__file__).parent.glob("i18n_extra_*.py")):
        spec = importlib.util.spec_from_file_location(f.stem, f)
        mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
        for k, v in mod.EXTRA.items():
            assert k not in D and k not in out, f"duplicate key {k} in {f.name}"
            out[k] = v
    return out


def main() -> None:
    target = Path(__file__).resolve().parents[2] / "frontend" / "src" / "i18n"
    target.mkdir(parents=True, exist_ok=True)
    for i, lang in enumerate(("ru", "kk")):
        flat = {k: v[i] for k, v in {**D, **extras()}.items()}
        bad = [k for k, v in flat.items() if "|" in v or "@" in v]
        assert not bad, bad
        data = nest(flat)
        # календарь из того же источника, что и у агентов
        data["weekday"] = {str(n + 1): w for n, w in enumerate(texts.WEEKDAY[lang])}
        data["weekday_short"] = {str(n + 1): w for n, w in enumerate(texts.WEEKDAY_SHORT[lang])}
        data["month"] = {str(n + 1): m for n, m in enumerate(texts.MONTH[lang])}
        data["part"] = {k: v for k, v in texts.PART_OF_DAY[lang].items()}
        (target / f"{lang}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", "utf-8")
        print(lang, len(flat), "ключей →", target / f"{lang}.json")

    # английский и турецкий: весь сайт из scripts/i18n_world/*.tsv (ключ, en, tr),
    # экран близкого — из i18n_elder_tr_en (его фразы выверены отдельно и важнее)
    from scripts.i18n_elder_tr_en import ELDER

    ru_flat = {k: v[0] for k, v in {**D, **extras()}.items()}
    world = world_strings()
    missing = [k for k in ru_flat if k not in world and k not in ELDER]
    assert not missing, f"нет перевода en/tr: {missing[:20]}"
    for i, lang in enumerate(("tr", "en")):
        flat = {k: (world[k][1] if lang == "tr" else world[k][0]) for k in ru_flat if k in world}
        flat.update({k: v[i] for k, v in ELDER.items()})
        for k, v in flat.items():
            assert "|" not in v and "@" not in v, (lang, k)
            if k in ru_flat:
                assert _params(v) == _params(ru_flat[k]), f"{lang}: параметры {k}: {v!r} ≠ {ru_flat[k]!r}"
        data = nest(flat)
        data["weekday"] = {str(n + 1): w for n, w in enumerate(texts.WEEKDAY[lang])}
        data["weekday_short"] = {str(n + 1): w for n, w in enumerate(texts.WEEKDAY_SHORT[lang])}
        data["month"] = {str(n + 1): m for n, m in enumerate(texts.MONTH[lang])}
        data["part"] = {k: v for k, v in texts.PART_OF_DAY[lang].items()}
        (target / f"{lang}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", "utf-8")
        print(lang, len(flat), "ключей →", target / f"{lang}.json")


def _params(text: str) -> set[str]:
    import re

    return set(re.findall(r"\{(\w+)\}", text))


def world_strings() -> dict[str, tuple[str, str]]:
    """scripts/i18n_world/*.tsv: ключ<TAB>английский<TAB>турецкий."""
    out: dict[str, tuple[str, str]] = {}
    for f in sorted((Path(__file__).parent / "i18n_world").glob("*.tsv")):
        for n, line in enumerate(f.read_text("utf-8").splitlines(), 1):
            if not line.strip():
                continue
            parts = line.split("\t")
            assert len(parts) == 3, f"{f.name}:{n}: нужно 3 колонки"
            key, en, tr = parts
            assert key not in out, f"повтор {key} в {f.name}"
            out[key] = (en, tr)
    return out

if __name__ == "__main__":
    main()
