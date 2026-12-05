import { body, fail, findFamily, ok, str } from "@/lib/api";
import { aiEnabled, intake } from "@/lib/ai";

type Ctx = { params: Promise<{ code: string }> };

/**
 * Агент-приёмщик: текст или фото рецепта → черновик задач.
 * Ничего не сохраняет. Сохранение — отдельным запросом на /agent/intake/confirm после проверки человеком.
 */
export async function POST(req: Request, { params }: Ctx) {
  const family = findFamily((await params).code);
  if (!family) return fail("Семья с таким кодом не найдена", 404);
  if (!aiEnabled()) return fail("ИИ сейчас недоступен. Добавьте задачу через форму ниже.", 503);
  const b = await body(req);
  const text = str(b.text, 2000);
  const image = typeof b.image === "string" ? b.image : "";
  if (image && (!/^data:image\/(jpeg|png|webp);base64,/.test(image) || image.length > 4_000_000)) {
    return fail("Фото должно быть JPEG, PNG или WebP размером до 3 МБ");
  }
  if (!text && !image) return fail("Напишите, что нужно делать, или приложите фото рецепта");
  try {
    const draft = await intake(family, { text, imageDataUrl: image || undefined });
    return ok({ draft });
  } catch (err) {
    console.warn("[ai:intake]", err instanceof Error ? err.message : err);
    return fail("Не получилось разобрать сообщение. Повторите позже или заполните форму ниже.", 502);
  }
}
