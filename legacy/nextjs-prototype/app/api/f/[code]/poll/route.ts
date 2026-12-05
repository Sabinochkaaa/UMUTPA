import { fail, findFamily, ok } from "@/lib/api";
import { activeEvent, repeatMs, tick } from "@/lib/schedule";
import { mutate } from "@/lib/store";
import { localParts } from "@/lib/time";

type Ctx = { params: Promise<{ code: string }> };

/**
 * Экран пожилого человека вызывает этот адрес каждые 10–15 секунд.
 * Тот же запрос служит сигналом «телефон на связи».
 */
export async function GET(_req: Request, { params }: Ctx) {
  const family = findFamily((await params).code);
  if (!family) return fail("Семья с таким кодом не найдена", 404);
  const now = new Date();

  const result = mutate((db) => {
    family.lastSeenAt = now.toISOString();
    tick(db, family, now);

    const ev = activeEvent(db, family, now);
    let active = null;
    if (ev) {
      const task = db.tasks.find((t) => t.id === ev.taskId);
      const first = ev.status !== "reminded";
      const repeatDue =
        ev.lastRemindedAt !== null && now.getTime() - new Date(ev.lastRemindedAt).getTime() >= repeatMs(family);
      const speak = first || repeatDue;
      if (speak) {
        ev.status = "reminded";
        ev.remindCount += 1;
        ev.lastRemindedAt = now.toISOString();
        ev.phoneOnline = true;
      }
      if (task) {
        active = {
          eventId: ev.id,
          type: task.type,
          title: task.title,
          hint: task.hint,
          phrase: task.phrase,
          audioUrl: task.audioUrl,
          speak,
          remindCount: ev.remindCount,
        };
      }
    }

    const today = localParts(now, family.tz);
    const todays = db.events.filter(
      (e) => e.familyCode === family.code && localParts(new Date(e.scheduledAt), family.tz).date === today.date
    );
    const doneToday = todays
      .filter((e) => e.status === "done" && e.confirmedAt)
      .sort((a, b) => (a.confirmedAt as string).localeCompare(b.confirmedAt as string))
      .map((e) => ({
        title: db.tasks.find((t) => t.id === e.taskId)?.title ?? "",
        at: localParts(new Date(e.confirmedAt as string), family.tz).time,
      }));
    const next = db.tasks
      .filter((t) => t.familyCode === family.code && t.active && t.time > today.time)
      .filter((t) => t.repeat === "daily" || t.date === today.date)
      .sort((a, b) => a.time.localeCompare(b.time))[0];

    return {
      elderName: family.elderName,
      lang: family.lang,
      now: today,
      active,
      doneToday,
      next: next ? { title: next.title, time: next.time } : null,
    };
  });

  return ok(result);
}
