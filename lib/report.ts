import { localParts, addDays } from "./time";
import type { Db, Family } from "./types";

export function buildReport(db: Db, family: Family, days: number, now: Date) {
  const today = localParts(now, family.tz).date;
  const out = [];
  let done = 0;
  let missed = 0;
  for (let i = 0; i < days; i++) {
    const date = addDays(today, -i);
    const items = db.events
      .filter((e) => e.familyCode === family.code && localParts(new Date(e.scheduledAt), family.tz).date === date)
      .sort((a, b) => a.scheduledAt.localeCompare(b.scheduledAt))
      .map((e) => {
        const task = db.tasks.find((t) => t.id === e.taskId);
        return {
          eventId: e.id,
          title: task?.title ?? "",
          type: task?.type ?? ("todo" as const),
          time: localParts(new Date(e.scheduledAt), family.tz).time,
          status: e.status,
          confirmedAt: e.confirmedAt ? localParts(new Date(e.confirmedAt), family.tz).time : null,
          confirmedBy: e.confirmedBy,
          phoneOnline: e.phoneOnline,
        };
      });
    done += items.filter((x) => x.status === "done").length;
    missed += items.filter((x) => x.status === "missed").length;
    out.push({ date, items });
  }
  return { days: out, totals: { done, missed } };
}
