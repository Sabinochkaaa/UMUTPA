import { read } from "./store";
import type { Family } from "./types";

export function ok(data: unknown, status = 200) {
  return Response.json(data, { status, headers: { "Cache-Control": "no-store" } });
}

export function fail(message: string, status = 400) {
  return Response.json({ error: message }, { status });
}

export function findFamily(code: string): Family | undefined {
  const c = code.trim().toUpperCase();
  return read().families.find((f) => f.code === c);
}

export async function body(req: Request): Promise<Record<string, unknown>> {
  try {
    const v = await req.json();
    return v && typeof v === "object" && !Array.isArray(v) ? (v as Record<string, unknown>) : {};
  } catch {
    return {};
  }
}

export function str(v: unknown, max: number): string {
  return typeof v === "string" ? v.trim().slice(0, max) : "";
}

export const LANGS = ["kk", "ru", "tr", "en"] as const;
export const TASK_TYPES = ["med", "visit", "todo"] as const;
