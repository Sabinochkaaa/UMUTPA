import type { Lang } from "../types";

export const LANG_NAME: Record<Lang, string> = {
  kk: "казахский (қазақ тілі)",
  ru: "русский",
  tr: "турецкий (Türkçe)",
  en: "английский",
};

export const WEEKDAY_RU = ["воскресенье", "понедельник", "вторник", "среда", "четверг", "пятница", "суббота"];

/** Запрещённые слова во фразах для пожилого человека (правила ТЗ). */
export const BANNED = [/деменц/i, /забыл/i, /деменция/i, /dementia/i, /forgot/i, /demans/i, /unuttun/i, /ұмыттыңыз/i];

export function wordCount(s: string): number {
  return s.trim().split(/\s+/).filter(Boolean).length;
}
