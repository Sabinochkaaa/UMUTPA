import fs from "node:fs";
import path from "node:path";
import type { Db } from "./types";

/**
 * Временное хранилище: один JSON-файл в .data/db.json.
 * Все обращения к данным идут через read() и mutate(), поэтому замена
 * на Supabase меняет только этот файл.
 * На хостинге без записи на диск данные живут в памяти процесса.
 */
const FILE = path.join(process.cwd(), ".data", "db.json");
const EMPTY: Db = { families: [], tasks: [], events: [], cards: [] };

const g = globalThis as unknown as { __umutpaDb?: Db };

function load(): Db {
  if (g.__umutpaDb) return g.__umutpaDb;
  let db: Db = structuredClone(EMPTY);
  try {
    db = { ...structuredClone(EMPTY), ...JSON.parse(fs.readFileSync(FILE, "utf8")) };
  } catch {
    // файла ещё нет
  }
  g.__umutpaDb = db;
  return db;
}

function persist(db: Db) {
  try {
    fs.mkdirSync(path.dirname(FILE), { recursive: true });
    fs.writeFileSync(FILE, JSON.stringify(db));
  } catch {
    // диск только для чтения: остаёмся в памяти
  }
}

export function read(): Db {
  return load();
}

export function mutate<T>(fn: (db: Db) => T): T {
  const db = load();
  const result = fn(db);
  persist(db);
  return result;
}

export function newId(): string {
  return crypto.randomUUID();
}

const CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789";

export function newFamilyCode(db: Db): string {
  for (;;) {
    const bytes = crypto.getRandomValues(new Uint8Array(6));
    const code = Array.from(bytes, (b) => CODE_ALPHABET[b % CODE_ALPHABET.length]).join("");
    if (!db.families.some((f) => f.code === code)) return code;
  }
}
