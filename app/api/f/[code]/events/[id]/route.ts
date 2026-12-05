import { body, fail, findFamily, ok } from "@/lib/api";
import { snoozeMs } from "@/lib/schedule";
import { mutate, read } from "@/lib/store";

type Ctx = { params: Promise<{ code: string; id: string }> };

/** Подтверждение или откладывание: с экрана пожилого человека или из кабинета родственника. */
export async function POST(req: Request, { params }: Ctx) {
  const { code, id } = await params;
  const family = findFamily(code);
  const ev = family && read().events.find((e) => e.id === id && e.familyCode === family.code);
  if (!family || !ev) return fail("Напоминание не найдено", 404);
  const b = await body(req);
  const now = new Date();

  if (b.action === "done") {
    const by = b.by === "voice" || b.by === "relative" ? b.by : "button";
    mutate(() => {
      // повторное подтверждение не меняет время первого
      if (ev.status !== "done") {
        ev.status = "done";
        ev.confirmedAt = now.toISOString();
        ev.confirmedBy = by;
      }
    });
    return ok({ event: ev });
  }
  if (b.action === "snooze") {
    if (ev.status === "done" || ev.status === "missed") return fail("Это напоминание уже закрыто");
    mutate(() => {
      ev.status = "snoozed";
      ev.snoozeUntil = new Date(now.getTime() + snoozeMs(family)).toISOString();
    });
    return ok({ event: ev });
  }
  return fail("Неизвестное действие");
}
