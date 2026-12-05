import { templatePhrase } from "../phrase";
import { localParts } from "../time";
import type { Family, TaskType } from "../types";
import { structured } from "./client";
import { LANG_NAME, WEEKDAY_RU } from "./langs";
import { phraseIsSafe } from "./reminder";

/**
 * Агент-приёмщик. Разбирает сообщение родственника (текст или фото рецепта)
 * в черновик задач. В расписание черновик попадает только после подтверждения человеком.
 */
export interface DraftTask {
  type: TaskType;
  title: string;
  hint: string;
  time: string;
  repeat: "daily" | "once";
  date: string | null;
  urgent: boolean;
  phrase: string;
  /** Поля, в которых агент не уверен: их нужно подсветить и проверить. */
  uncertain: ("title" | "time" | "date" | "repeat")[];
}

export interface Draft {
  tasks: DraftTask[];
  /** Один уточняющий вопрос, если без ответа задачу не составить. */
  question: string | null;
  /** Короткий ответ родственнику на языке его сообщения. */
  reply: string;
  /** Язык сообщения родственника: kk, ru, tr, en. */
  replyLang: string;
}

const SYSTEM = `Ты агент-приёмщик сервиса напоминаний для пожилого человека с нарушениями памяти.
Родственник пишет, что и когда пожилой человек должен делать. Сообщение может быть на казахском, русском, турецком или английском, можно вперемешку, или это фото рецепта или листка назначений.

Разбери сообщение на отдельные задачи. Для каждой задачи:
- type: "med" для лекарств, "visit" для встреч и приёмов врача, "todo" для остальных дел.
- title: коротко, что сделать, на ЯЗЫКЕ ПОЖИЛОГО ЧЕЛОВЕКА (указан во входных данных). Название лекарства сохраняй как написано.
- hint: где лежит вещь или как её узнать, если родственник это сказал, на языке пожилого человека. Иначе пустая строка.
- time: "HH:MM" по 24 часа. Если сказано «утром», «днём», «вечером», «перед сном» без часа, ставь 09:00, 13:00, 19:00, 21:30 и добавь "time" в uncertain.
- repeat: "daily", если это регулярно или не сказано, что разово; "once" для разовых встреч и дел.
- date: для "once" дата "YYYY-MM-DD", считая от сегодняшней даты во входных данных («завтра», «в пятницу»). Для "daily" null.
- urgent: true для лекарств, иначе false.
- phrase: голосовое напоминание на языке пожилого человека, до 12 слов, одно действие, обращение по имени как указано, тёплый тон, без слов «деменция» и «вы забыли», без дозировок и советов, которых нет в сообщении.
- uncertain: поля, в которых ты не уверен (плохо читается фото, двусмысленное время, неясно разово или каждый день).

Если одно лекарство нужно несколько раз в день, сделай отдельную задачу на каждое время.

Строгие правила:
- Не давай медицинских советов, не меняй и не дополняй дозировки, не придумывай лекарства и время.
- Если в сообщении нет ни одной задачи или не ясно главное (что делать), верни пустой список и задай один короткий вопрос в question.
- Если всё понятно, question = null.
- reply: одна-две короткие фразы родственнику на ЯЗЫКЕ ЕГО СООБЩЕНИЯ: что ты понял, и что нужно проверить и подтвердить.
- replyLang: код языка сообщения родственника: kk, ru, tr или en.`;

const SCHEMA = {
  type: "object",
  properties: {
    tasks: {
      type: "array",
      items: {
        type: "object",
        properties: {
          type: { type: "string", enum: ["med", "visit", "todo"] },
          title: { type: "string" },
          hint: { type: "string" },
          time: { type: "string" },
          repeat: { type: "string", enum: ["daily", "once"] },
          date: { type: ["string", "null"] },
          urgent: { type: "boolean" },
          phrase: { type: "string" },
          uncertain: { type: "array", items: { type: "string", enum: ["title", "time", "date", "repeat"] } },
        },
        required: ["type", "title", "hint", "time", "repeat", "date", "urgent", "phrase", "uncertain"],
        additionalProperties: false,
      },
    },
    question: { type: ["string", "null"] },
    reply: { type: "string" },
    replyLang: { type: "string", enum: ["kk", "ru", "tr", "en"] },
  },
  required: ["tasks", "question", "reply", "replyLang"],
  additionalProperties: false,
};

const TIME = /^([01]\d|2[0-3]):[0-5]\d$/;
const DATE = /^\d{4}-\d{2}-\d{2}$/;

/** Чистит ответ модели: неверное время и дату помечает как неуверенные, а не пропускает молча. */
export function cleanDraft(raw: Draft, family: Pick<Family, "elderName" | "lang">): Draft {
  const tasks = raw.tasks.slice(0, 12).map((t) => {
    const uncertain = new Set(t.uncertain);
    let time = t.time.trim();
    if (/^\d:\d\d$/.test(time)) time = "0" + time;
    if (!TIME.test(time)) {
      time = "09:00";
      uncertain.add("time");
    }
    let date = t.repeat === "once" ? t.date : null;
    if (t.repeat === "once" && (!date || !DATE.test(date))) {
      date = null;
      uncertain.add("date");
    }
    const title = t.title.trim().slice(0, 120);
    const hint = t.hint.trim().slice(0, 200);
    const phrase = phraseIsSafe(t.phrase) ? t.phrase.trim() : templatePhrase(family.lang, family.elderName, title, hint);
    return { ...t, title, hint, time, date, phrase, urgent: t.type === "med" ? true : t.urgent, uncertain: [...uncertain] };
  });
  return { ...raw, tasks: tasks.filter((t) => t.title) };
}

export async function intake(
  family: Pick<Family, "elderName" | "lang" | "tz" | "notes">,
  message: { text?: string; imageDataUrl?: string },
  now = new Date()
): Promise<Draft> {
  const today = localParts(now, family.tz);
  const context = JSON.stringify({
    elder_language: LANG_NAME[family.lang],
    address_as: family.elderName,
    family_notes: family.notes || null,
    today: today.date,
    weekday: WEEKDAY_RU[today.weekday],
    now: today.time,
  });
  const content: Parameters<typeof structured>[0]["input"] = [
    { type: "input_text", text: `Данные:\n${context}\n\nСообщение родственника:\n${message.text?.trim() || "(текста нет, см. фото)"}` },
  ];
  if (message.imageDataUrl) content.push({ type: "input_image", image_url: message.imageDataUrl, detail: "auto" });

  const raw = await structured<Draft>({ name: "schedule_draft", schema: SCHEMA, system: SYSTEM, input: content, timeoutMs: 30_000 });
  return cleanDraft(raw, family);
}
