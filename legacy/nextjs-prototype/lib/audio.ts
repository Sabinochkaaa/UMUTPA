import fs from "node:fs";
import path from "node:path";
import { newId } from "./store";

/**
 * Хранилище аудиофайлов: озвученные фразы и записи голоса близких.
 * Сейчас файлы в .data/audio, адрес /api/audio/<id>.
 * При переходе на Supabase сюда подставляется Storage: остальной код зовёт только saveAudio и loadAudio.
 */
const DIR = path.join(process.cwd(), ".data", "audio");
const memory = new Map<string, { data: Buffer; mime: string }>();
const MIME_EXT: Record<string, string> = { "audio/mpeg": "mp3", "audio/webm": "webm", "audio/mp4": "mp4", "audio/ogg": "ogg", "audio/wav": "wav" };

export function saveAudio(data: Buffer, mime = "audio/mpeg"): string {
  const type = mime.split(";")[0];
  const id = `${newId()}.${MIME_EXT[type] ?? "bin"}`;
  try {
    fs.mkdirSync(DIR, { recursive: true });
    fs.writeFileSync(path.join(DIR, id), data);
  } catch {
    memory.set(id, { data, mime: type });
  }
  return `/api/audio/${id}`;
}

export function loadAudio(id: string): { data: Buffer; mime: string } | null {
  if (!/^[0-9a-f-]{36}\.(mp3|webm|mp4|ogg|wav|bin)$/.test(id)) return null;
  const mem = memory.get(id);
  if (mem) return mem;
  try {
    const data = fs.readFileSync(path.join(DIR, id));
    const ext = id.split(".").pop() as string;
    const mime = Object.entries(MIME_EXT).find(([, e]) => e === ext)?.[0] ?? "application/octet-stream";
    return { data, mime };
  } catch {
    return null;
  }
}

export function deleteAudio(url: string | null) {
  if (!url?.startsWith("/api/audio/")) return;
  const id = url.slice("/api/audio/".length);
  memory.delete(id);
  try {
    fs.unlinkSync(path.join(DIR, id));
  } catch {}
}
