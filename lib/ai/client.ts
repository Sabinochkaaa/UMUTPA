import OpenAI from "openai";

/**
 * Общий клиент OpenAI для всех агентов. Ключ только на сервере, в OPENAI_API_KEY.
 * Без ключа агенты не вызываются, и всё работает на запасных шаблонах.
 */
export const MODELS = {
  text: process.env.OPENAI_TEXT_MODEL || "gpt-6.1-terra",
  tts: process.env.OPENAI_TTS_MODEL || "gpt-4o-mini-tts",
  ttsVoice: process.env.OPENAI_TTS_VOICE || "marin",
  stt: process.env.OPENAI_STT_MODEL || "gpt-transcribe",
};

let client: OpenAI | null = null;

export function aiEnabled(): boolean {
  return Boolean(process.env.OPENAI_API_KEY);
}

export function openai(): OpenAI {
  if (!aiEnabled()) throw new Error("OPENAI_API_KEY не задан");
  client ??= new OpenAI({ apiKey: process.env.OPENAI_API_KEY, maxRetries: 1 });
  return client;
}

type Schema = Record<string, unknown>;
type Content =
  | string
  | ({ type: "input_text"; text: string } | { type: "input_image"; image_url: string; detail: "auto" })[];

/**
 * Запрос к текстовой модели со строгой JSON-схемой ответа.
 * Бросает ошибку при сбое или таймауте: вызывающий код решает, какой запасной путь включить.
 */
export async function structured<T>(opts: {
  name: string;
  schema: Schema;
  system: string;
  input: Content;
  timeoutMs?: number;
}): Promise<T> {
  const res = await openai().responses.create(
    {
      model: MODELS.text,
      input: [
        { role: "system", content: opts.system },
        { role: "user", content: opts.input },
      ],
      text: { format: { type: "json_schema", name: opts.name, strict: true, schema: opts.schema } },
    },
    { timeout: opts.timeoutMs ?? 20_000 }
  );
  if (!res.output_text) throw new Error("Модель вернула пустой ответ");
  return JSON.parse(res.output_text) as T;
}

/** Выполняет задачу агента, а при любой ошибке возвращает запасной результат. */
export async function withFallback<T>(label: string, run: () => Promise<T>, fallback: () => T): Promise<{ value: T; ai: boolean }> {
  if (!aiEnabled()) return { value: fallback(), ai: false };
  try {
    return { value: await run(), ai: true };
  } catch (err) {
    console.warn(`[ai:${label}] запасной путь:`, err instanceof Error ? err.message : err);
    return { value: fallback(), ai: false };
  }
}
