import { toFile } from "openai";
import type { Lang } from "../types";
import { aiEnabled, MODELS, openai } from "./client";

const TTS_INSTRUCTIONS: Record<Lang, string> = {
  kk: "Speak Kazakh. Slow, calm and warm, like a caring relative talking to an elderly person. Clear pronunciation, short pauses between phrases.",
  ru: "Speak Russian. Slow, calm and warm, like a caring relative talking to an elderly person. Clear pronunciation, short pauses between phrases.",
  tr: "Speak Turkish. Slow, calm and warm, like a caring relative talking to an elderly person. Clear pronunciation, short pauses between phrases.",
  en: "Speak English. Slow, calm and warm, like a caring relative talking to an elderly person. Clear pronunciation, short pauses between phrases.",
};

/** Озвучка фразы в mp3. Возвращает null, если озвучка недоступна: экран тогда покажет текст и попробует голос браузера. */
export async function synthesize(text: string, lang: Lang, timeoutMs = 20_000): Promise<Buffer | null> {
  if (!aiEnabled() || !text.trim()) return null;
  try {
    const res = await openai().audio.speech.create(
      {
        model: MODELS.tts,
        voice: MODELS.ttsVoice,
        input: text.slice(0, 1000),
        instructions: TTS_INSTRUCTIONS[lang],
        response_format: "mp3",
        speed: 0.9,
      },
      { timeout: timeoutMs }
    );
    return Buffer.from(await res.arrayBuffer());
  } catch (err) {
    console.warn("[ai:tts] озвучка не удалась:", err instanceof Error ? err.message : err);
    return null;
  }
}

const EXT: Record<string, string> = {
  "audio/webm": "webm",
  "audio/ogg": "ogg",
  "audio/mp4": "mp4",
  "audio/x-m4a": "m4a",
  "audio/m4a": "m4a",
  "audio/mpeg": "mp3",
  "audio/mp3": "mp3",
  "audio/wav": "wav",
  "audio/x-wav": "wav",
};

export function audioExt(mime: string): string | null {
  return EXT[mime.split(";")[0].trim().toLowerCase()] ?? null;
}

/** Слова, которые пожилой человек чаще всего говорит в ответ на напоминание: подсказка для распознавания. */
const KEYWORDS: Record<Lang, string[]> = {
  kk: ["іштім", "істедім", "жасадым", "кейін", "иә", "жоқ", "дәрі", "таблетка", "қайтала"],
  ru: ["выпила", "выпил", "сделала", "сделал", "потом", "позже", "да", "нет", "таблетку"],
  tr: ["içtim", "yaptım", "sonra", "evet", "hayır", "ilaç"],
  en: ["took it", "done", "later", "yes", "no", "pill"],
};

/**
 * Распознавание речи. Передаём только язык пожилого человека и русский, а не все четыре: так меньше ошибок.
 * Если модель не принимает список языков (например, запасная gpt-4o-transcribe), повторяем с одним языком.
 */
export async function transcribe(audio: Buffer, mime: string, lang: Lang): Promise<string | null> {
  if (!aiEnabled()) return null;
  const ext = audioExt(mime) ?? "webm";
  const languages = lang === "ru" ? ["ru"] : [lang, "ru"];
  const file = () => toFile(audio, `speech.${ext}`, { type: mime.split(";")[0] });
  try {
    const params = MODELS.stt === "gpt-transcribe"
      ? { model: MODELS.stt, file: await file(), languages, keywords: [...KEYWORDS[lang], ...(lang === "ru" ? [] : KEYWORDS.ru)] }
      : { model: MODELS.stt, file: await file(), language: lang };
    const res = await openai().audio.transcriptions.create(params, { timeout: 20_000 });
    return res.text.trim();
  } catch (err) {
    console.warn("[ai:stt] распознавание не удалось:", err instanceof Error ? err.message : err);
    return null;
  }
}
