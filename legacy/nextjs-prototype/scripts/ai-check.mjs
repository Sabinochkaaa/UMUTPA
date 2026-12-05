/**
 * Проверки первого часа из ТЗ: модель, казахская озвучка, распознавание речи, приёмщик.
 * Запуск: npm run ai:check
 * Ключ берётся из OPENAI_API_KEY или из файла .env.local.
 * Аудио сохраняется в .data/check — послушайте его втроём.
 */
import fs from "node:fs";
import path from "node:path";
import OpenAI, { toFile } from "openai";

try {
  for (const line of fs.readFileSync(".env.local", "utf8").split("\n")) {
    const m = line.match(/^\s*([A-Z0-9_]+)\s*=\s*(.*)\s*$/);
    if (m && !process.env[m[1]]) process.env[m[1]] = m[2].replace(/^["']|["']$/g, "");
  }
} catch {}

if (!process.env.OPENAI_API_KEY) {
  console.error("Нет OPENAI_API_KEY. Создайте .env.local по образцу .env.example.");
  process.exit(1);
}

const TEXT = process.env.OPENAI_TEXT_MODEL || "gpt-6.1-terra";
const TTS = process.env.OPENAI_TTS_MODEL || "gpt-4o-mini-tts";
const STT = process.env.OPENAI_STT_MODEL || "gpt-transcribe";
const client = new OpenAI({ maxRetries: 0 });
const out = path.join(".data", "check");
fs.mkdirSync(out, { recursive: true });
const results = [];
const step = async (name, fn) => {
  const t0 = Date.now();
  try {
    const detail = await fn();
    results.push([name, "ok", `${Date.now() - t0} мс`, detail ?? ""]);
  } catch (e) {
    results.push([name, "ОШИБКА", `${Date.now() - t0} мс`, e?.message ?? String(e)]);
  }
};

const PHRASES = [
  "Әсел апа, қан қысымының дәрісін ішетін уақыт келді.",
  "Апа, ақ қорап ас үйде тұр. Бір таблетка ішіңіз.",
  "Әсел апа, түскі ас ішейік.",
  "Апа, сағат үште дәрігерге барасыз.",
  "Бұл Айгүл, сіздің қызыңыз. Ол Астанада тұрады.",
];

await step(`Текстовая модель ${TEXT}`, async () => {
  const r = await client.responses.create({ model: TEXT, input: "Ответь одним словом: работает" });
  return r.output_text.trim();
});

for (const voice of ["marin", "cedar"]) {
  await step(`Озвучка ${TTS}, голос ${voice}`, async () => {
    for (let i = 0; i < PHRASES.length; i++) {
      const res = await client.audio.speech.create({
        model: TTS, voice, input: PHRASES[i], response_format: "mp3", speed: 0.9,
        instructions: "Speak Kazakh. Slow, calm and warm, like a caring relative talking to an elderly person.",
      });
      fs.writeFileSync(path.join(out, `kk-${voice}-${i + 1}.mp3`), Buffer.from(await res.arrayBuffer()));
    }
    return `${PHRASES.length} файлов в ${out}`;
  });
}

await step(`Распознавание ${STT} с языком kk (по озвученным фразам)`, async () => {
  const heard = [];
  for (let i = 0; i < 3; i++) {
    const file = path.join(out, `kk-marin-${i + 1}.mp3`);
    if (!fs.existsSync(file)) throw new Error("нет файлов озвучки");
    const params = { model: STT, file: await toFile(fs.readFileSync(file), "a.mp3", { type: "audio/mpeg" }) };
    if (STT === "gpt-transcribe") params.languages = ["kk", "ru"];
    else params.language = "kk";
    const r = await client.audio.transcriptions.create(params);
    heard.push(`«${r.text.trim()}»`);
  }
  return heard.join(" | ");
});

await step("Приёмщик на турецком: формат ответа", async () => {
  const r = await client.responses.create({
    model: TEXT,
    input: "Разбери на задачи и ответь JSON вида {\"tasks\":[{\"time\":\"HH:MM\",\"title\":\"...\"}]}, названия на казахском: Anneme sabah 9'da tansiyon ilacı, akşam 8'de vitamin.",
    text: { format: { type: "json_object" } },
  });
  return r.output_text.trim().slice(0, 200);
});

console.log("\nРезультаты проверки первого часа:\n");
for (const [name, status, time, detail] of results) console.log(`${status === "ok" ? "✓" : "✗"} ${name} (${time})\n   ${detail}\n`);
console.log("Дальше: послушайте файлы в .data/check и решите, оставляем ли озвучку OpenAI на казахском.");
process.exit(results.some((r) => r[1] !== "ok") ? 1 : 0);
