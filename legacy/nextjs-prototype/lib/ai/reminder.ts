import { templatePhrase } from "../phrase";
import type { Family, Lang, Task } from "../types";
import { structured, withFallback } from "./client";
import { BANNED, LANG_NAME, wordCount } from "./langs";

/**
 * Агент-напоминатель, часть 1: тёплая фраза напоминания.
 * Составляется один раз, когда родственник сохраняет задачу, а не в момент напоминания.
 */
const PHRASE_SYSTEM = `Ты составляешь голосовое напоминание для пожилого человека с нарушениями памяти.
Правила:
- Пиши только на языке, который указан во входных данных, грамотно и естественно.
- До 12 слов. Одно действие. Обратись по имени, как указано.
- Тёплый, спокойный тон. Простые частые слова, без медицинских терминов.
- Если есть подсказка, где лежит вещь, коротко включи её.
- Не используй слова «деменция», «вы забыли», «опять», не упрекай.
- Не добавляй ничего, чего нет в задаче: никаких дозировок, советов, причин.`;

const PHRASE_SCHEMA = {
  type: "object",
  properties: { phrase: { type: "string" } },
  required: ["phrase"],
  additionalProperties: false,
};

export function phraseIsSafe(phrase: string): boolean {
  const p = phrase.trim();
  return p.length > 0 && p.length <= 160 && wordCount(p) <= 14 && !BANNED.some((r) => r.test(p));
}

export async function makePhrase(
  family: Pick<Family, "elderName" | "lang" | "notes">,
  task: Pick<Task, "type" | "title" | "hint">
): Promise<{ phrase: string; ai: boolean }> {
  const fallback = () => templatePhrase(family.lang, family.elderName, task.title, task.hint);
  const { value, ai } = await withFallback(
    "phrase",
    async () => {
      const r = await structured<{ phrase: string }>({
        name: "reminder_phrase",
        schema: PHRASE_SCHEMA,
        system: PHRASE_SYSTEM,
        timeoutMs: 12_000,
        input: JSON.stringify({
          language: LANG_NAME[family.lang],
          address_as: family.elderName,
          family_notes: family.notes || null,
          task_type: { med: "лекарство", visit: "встреча", todo: "дело" }[task.type],
          task: task.title,
          hint: task.hint || null,
        }),
      });
      if (!phraseIsSafe(r.phrase)) throw new Error(`фраза не прошла проверку: ${r.phrase}`);
      return r.phrase.trim();
    },
    fallback
  );
  return { phrase: value, ai };
}

/**
 * Агент-напоминатель, часть 2: понимает ответ пожилого человека.
 * Модель только определяет намерение. Ответ на вопрос «я уже пила таблетку?»
 * код строит сам по событиям в базе, модель его не придумывает.
 */
export type Intent = "done" | "later" | "ask_status" | "unclear";

const REPLY_SYSTEM = `Ты понимаешь короткий устный ответ пожилого человека на напоминание.
Человек может говорить на казахском, русском, турецком или английском, с ошибками распознавания речи.
Определи намерение:
- "done": человек говорит, что уже сделал то, о чём напомнили (например «иә, іштім», «да, выпила», «сделал», «evet, içtim»).
- "later": просит напомнить позже или говорит, что сделает потом («кейін», «потом», «чуть позже», «sonra»).
- "ask_status": спрашивает, делал ли он уже что-то сегодня («я пила таблетку?», «мен дәрі іштім бе?»). Укажи task_id задачи из списка, о которой спрашивают. Если не ясно, о какой, а напоминание активно, бери активную задачу.
- "unclear": всё остальное, в том числе тревожные или непонятные фразы.
Если сомневаешься между "done" и другим, выбирай не "done": непонятный ответ не считается выполнением.`;

const REPLY_SCHEMA = {
  type: "object",
  properties: {
    intent: { type: "string", enum: ["done", "later", "ask_status", "unclear"] },
    task_id: { type: ["string", "null"] },
  },
  required: ["intent", "task_id"],
  additionalProperties: false,
};

export async function understandReply(input: {
  utterance: string;
  activeTaskId: string | null;
  tasks: Pick<Task, "id" | "title">[];
}): Promise<{ intent: Intent; taskId: string | null; ai: boolean }> {
  const text = input.utterance.trim();
  const { value, ai } = await withFallback(
    "reply",
    async () => {
      const r = await structured<{ intent: Intent; task_id: string | null }>({
        name: "elder_reply",
        schema: REPLY_SCHEMA,
        system: REPLY_SYSTEM,
        timeoutMs: 10_000,
        input: JSON.stringify({
          utterance: text,
          active_task_id: input.activeTaskId,
          todays_tasks: input.tasks.map((t) => ({ id: t.id, title: t.title })),
        }),
      });
      const known = r.task_id && input.tasks.some((t) => t.id === r.task_id) ? r.task_id : null;
      return { intent: r.intent, taskId: known ?? (r.intent === "ask_status" ? input.activeTaskId : null) };
    },
    () => ({ intent: "unclear" as Intent, taskId: null })
  );
  return { ...value, ai };
}

/** Ответы пожилому человеку. Шаблоны, а не модель: так они всегда точны. */
export function answerText(
  lang: Lang,
  kind: "done" | "later" | "unclear" | "status_done" | "status_none",
  opts: { title?: string; at?: string } = {}
): string {
  const t = opts.title ?? "";
  const at = opts.at ?? "";
  const A: Record<Lang, Record<typeof kind, string>> = {
    kk: {
      done: "Рақмет! Белгіледім.",
      later: "Жарайды, сәл кейін еске саламын.",
      unclear: "Түсінбедім. Батырманы басыңызшы.",
      status_done: `Иә, ${t}: бүгін сағат ${at}.`,
      status_none: `${t}: бүгін әзірге белгіленбеген.`,
    },
    ru: {
      done: "Спасибо! Я отметила.",
      later: "Хорошо, напомню чуть позже.",
      unclear: "Я не поняла. Нажмите, пожалуйста, кнопку.",
      status_done: `Да, ${t}: сегодня в ${at}.`,
      status_none: `${t}: сегодня пока не отмечено.`,
    },
    tr: {
      done: "Teşekkürler! İşaretledim.",
      later: "Tamam, biraz sonra hatırlatırım.",
      unclear: "Anlayamadım. Lütfen düğmeye basın.",
      status_done: `Evet, ${t}: bugün saat ${at}.`,
      status_none: `${t}: bugün henüz işaretlenmedi.`,
    },
    en: {
      done: "Thank you! I've marked it.",
      later: "All right, I'll remind you a bit later.",
      unclear: "I didn't understand. Please press the button.",
      status_done: `Yes, ${t}: today at ${at}.`,
      status_none: `${t}: not marked yet today.`,
    },
  };
  return A[lang][kind];
}
