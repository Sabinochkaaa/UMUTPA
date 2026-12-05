import { ok } from "@/lib/api";
import { aiEnabled, MODELS } from "@/lib/ai";

/** Включён ли ИИ и какие модели настроены. Ключ не возвращается. */
export async function GET() {
  return ok({ enabled: aiEnabled(), models: MODELS });
}
