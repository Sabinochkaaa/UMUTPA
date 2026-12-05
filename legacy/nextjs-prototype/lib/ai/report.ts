import type { EventStatus, Family, TaskType } from "../types";
import { structured, withFallback } from "./client";

/** Агент-отчётчик. Закономерности ищет код, модель только пересказывает их словами. */
export interface ReportDay {
  date: string;
  items: { title: string; type: TaskType; time: string; status: EventStatus; confirmedAt: string | null }[];
}

export interface Pattern {
  kind: "missed_streak" | "late" | "phone_offline";
  title: string;
  days: number;
}

/**
 * Подряд пропущенные дни по каждой задаче, считая от последнего дня.
 * days[0] — сегодня. Сегодняшние ещё не наступившие задачи в отчёт не попадают,
 * поэтому сегодняшний день тоже учитывается.
 */
export function findPatterns(days: ReportDay[]): Pattern[] {
  const titles = new Set(days.flatMap((d) => d.items.map((i) => i.title)));
  const out: Pattern[] = [];
  for (const title of titles) {
    let streak = 0;
    for (const d of days) {
      const it = d.items.filter((i) => i.title === title);
      if (it.length === 0) continue;
      if (it.every((i) => i.status === "missed")) streak++;
      else if (it.some((i) => i.status === "done")) break;
    }
    if (streak >= 2) out.push({ kind: "missed_streak", title, days: streak });

    // выполнено, но с опозданием больше 30 минут три раза и чаще
    let late = 0;
    for (const d of days) {
      for (const i of d.items.filter((x) => x.title === title && x.status === "done" && x.confirmedAt)) {
        const [h1, m1] = i.time.split(":").map(Number);
        const [h2, m2] = (i.confirmedAt as string).split(":").map(Number);
        if (h2 * 60 + m2 - (h1 * 60 + m1) > 30) late++;
      }
    }
    if (late >= 3) out.push({ kind: "late", title, days: late });
  }
  return out.sort((a, b) => b.days - a.days);
}

function ruPlural(n: number, one: string, few: string, many: string): string {
  const a = n % 10;
  const b = n % 100;
  if (a === 1 && b !== 11) return one;
  if (a >= 2 && a <= 4 && (b < 12 || b > 14)) return few;
  return many;
}

function fallbackSummary(lang: "kk" | "ru", done: number, missed: number, patterns: Pattern[]): string {
  const lines: string[] = [];
  if (lang === "kk") {
    lines.push(`Соңғы күндері ${done} іс орындалды, ${missed} өткізіп алынды.`);
    for (const p of patterns) {
      if (p.kind === "missed_streak") lines.push(`«${p.title}» қатарынан ${p.days} күн өткізіп алынды.`);
      if (p.kind === "late") lines.push(`«${p.title}» ${p.days} рет кешігіп орындалды.`);
    }
  } else {
    lines.push(`За последние дни сделано ${done}, пропущено ${missed}.`);
    for (const p of patterns) {
      if (p.kind === "missed_streak") lines.push(`«${p.title}» пропущено ${p.days} ${ruPlural(p.days, "день", "дня", "дней")} подряд.`);
      if (p.kind === "late") lines.push(`«${p.title}» ${p.days} ${ruPlural(p.days, "раз", "раза", "раз")} выполнено с опозданием.`);
    }
  }
  return lines.join(" ");
}

const SYSTEM = `Ты пишешь короткий отчёт для родственников пожилого человека с нарушениями памяти: что было сделано и пропущено за последние дни.
Правила:
- Пиши на языке, который указан во входных данных.
- 2–4 коротких предложения. Сначала главное: есть ли повод для беспокойства.
- Опирайся только на цифры и закономерности из входных данных. Ничего не придумывай.
- Не давай медицинских советов и не делай выводов о здоровье. Можно предложить простое действие для семьи: позвонить в это время, проверить, где лежит лекарство, перенести время.
- Без оценок и упрёков в адрес пожилого человека.
- Названия задач приводи как есть.`;

const SCHEMA = {
  type: "object",
  properties: { summary: { type: "string" } },
  required: ["summary"],
  additionalProperties: false,
};

const cache = new Map<string, { summary: string; ai: boolean }>();

export async function summarize(
  family: Pick<Family, "code" | "elderName">,
  days: ReportDay[],
  lang: "kk" | "ru"
): Promise<{ summary: string; patterns: Pattern[]; ai: boolean }> {
  const done = days.reduce((n, d) => n + d.items.filter((i) => i.status === "done").length, 0);
  const missed = days.reduce((n, d) => n + d.items.filter((i) => i.status === "missed").length, 0);
  const patterns = findPatterns(days);

  // отчёт пересчитывается только когда изменились события, а не при каждом обновлении страницы
  const key = `${family.code}|${lang}|${days[0]?.date}|${done}|${missed}|${JSON.stringify(patterns)}`;
  const hit = cache.get(key);
  if (hit) return { ...hit, patterns };

  const { value, ai } = await withFallback(
    "report",
    async () =>
      (
        await structured<{ summary: string }>({
          name: "family_report",
          schema: SCHEMA,
          system: SYSTEM,
          timeoutMs: 20_000,
          input: JSON.stringify({
            language: lang === "kk" ? "казахский" : "русский",
            person: family.elderName,
            period_days: days.length,
            totals: { done, missed },
            patterns,
            per_day: days.map((d) => ({
              date: d.date,
              missed: d.items.filter((i) => i.status === "missed").map((i) => `${i.time} ${i.title}`),
              done: d.items.filter((i) => i.status === "done").length,
            })),
          }),
        })
      ).summary.trim(),
    () => fallbackSummary(lang, done, missed, patterns)
  );
  cache.set(key, { summary: value, ai });
  return { summary: value, patterns, ai };
}
