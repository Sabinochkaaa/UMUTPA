import type { Lang } from "./types";

/**
 * Запасной шаблон фразы напоминания. Работает без языковой модели.
 * Позже агент-напоминатель будет предлагать фразу теплее, а этот шаблон
 * останется на случай, если модель не ответила.
 */
export function templatePhrase(lang: Lang, elderName: string, title: string, hint: string): string {
  const name = elderName.trim();
  const t = title.trim();
  const h = hint.trim();
  const tail = h ? ` ${h.endsWith(".") ? h : h + "."}` : "";
  switch (lang) {
    case "kk":
      return `${name}, қазір уақыты келді: ${t}.${tail}`;
    case "tr":
      return `${name}, şimdi zamanı: ${t}.${tail}`;
    case "en":
      return `${name}, it is time: ${t}.${tail}`;
    default:
      return `${name}, сейчас пора: ${t}.${tail}`;
  }
}
