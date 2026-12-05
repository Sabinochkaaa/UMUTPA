import { body, fail, findFamily, ok, str, TASK_TYPES } from "@/lib/api";
import { prepareTask } from "@/lib/ai";
import { tick } from "@/lib/schedule";
import { mutate, newId, read } from "@/lib/store";
import { localParts } from "@/lib/time";
import type { Task, TaskType } from "@/lib/types";

type Ctx = { params: Promise<{ code: string }> };

export async function GET(_req: Request, { params }: Ctx) {
  const family = findFamily((await params).code);
  if (!family) return fail("Семья с таким кодом не найдена", 404);
  const now = new Date();
  mutate((db) => tick(db, family, now));
  const db = read();
  const today = localParts(now, family.tz).date;
  const tasks = db.tasks
    .filter((t) => t.familyCode === family.code)
    .sort((a, b) => a.time.localeCompare(b.time))
    .map((t) => {
      const ev = db.events
        .filter((e) => e.taskId === t.id && localParts(new Date(e.scheduledAt), family.tz).date === today)
        .sort((a, b) => b.scheduledAt.localeCompare(a.scheduledAt))[0];
      return {
        ...t,
        today: ev
          ? {
              eventId: ev.id,
              status: ev.status,
              at: ev.confirmedAt ? localParts(new Date(ev.confirmedAt), family.tz).time : null,
            }
          : null,
      };
    });
  return ok({ tasks, today });
}

export async function POST(req: Request, { params }: Ctx) {
  const family = findFamily((await params).code);
  if (!family) return fail("Семья с таким кодом не найдена", 404);
  const b = await body(req);
  const title = str(b.title, 120);
  const time = str(b.time, 5);
  if (!title) return fail("Напишите, что нужно сделать");
  if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(time)) return fail("Укажите время в формате ЧЧ:ММ");
  const repeat = b.repeat === "once" ? "once" : "daily";
  const date = str(b.date, 10);
  if (repeat === "once" && !/^\d{4}-\d{2}-\d{2}$/.test(date)) return fail("Для разовой задачи укажите дату");
  const type = (TASK_TYPES as readonly string[]).includes(b.type as string) ? (b.type as TaskType) : "todo";
  const hint = str(b.hint, 200);
  const task: Task = {
    id: newId(),
    familyCode: family.code,
    type,
    title,
    hint,
    time,
    repeat,
    date: repeat === "once" ? date : null,
    urgent: typeof b.urgent === "boolean" ? b.urgent : type === "med",
    active: true,
    phrase: str(b.phrase, 240),
    audioUrl: null,
    createdAt: new Date().toISOString(),
  };
  // фраза от агента-напоминателя (или по шаблону) и готовое аудио — заранее, до времени напоминания
  Object.assign(task, await prepareTask(family, task));
  mutate((db) => db.tasks.push(task));
  return ok({ task }, 201);
}
