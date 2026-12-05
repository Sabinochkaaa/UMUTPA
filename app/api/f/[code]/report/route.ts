import { fail, findFamily, ok } from "@/lib/api";
import { tick } from "@/lib/schedule";
import { mutate, read } from "@/lib/store";
import { addDays, localParts } from "@/lib/time";

type Ctx = { params: Promise<{ code: string }> };

export async function GET(req: Request, { params }: Ctx) {
  const family = findFamily((await params).code);
  if (!family) return fail("Семья с таким кодом не найдена", 404);
  const daysParam = Number(new URL(req.url).searchParams.get("days"));
  const days = Number.isFinite(daysParam) && daysParam >= 1 && daysParam <= 31 ? Math.round(daysParam) : 7;
  const now = new Date();
  mutate((db) => tick(db, family, now));
  const db = read();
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
          type: task?.type ?? "todo",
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
  return ok({ days: out, totals: { done, missed }, summary: null });
}
