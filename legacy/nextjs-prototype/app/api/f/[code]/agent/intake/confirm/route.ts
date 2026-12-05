import { body, fail, findFamily, ok, str, TASK_TYPES } from "@/lib/api";
import { prepareTask } from "@/lib/ai";
import { mutate, newId } from "@/lib/store";
import type { Task, TaskType } from "@/lib/types";

type Ctx = { params: Promise<{ code: string }> };

/** Родственник проверил черновик и подтвердил. Только теперь задачи попадают в расписание. */
export async function POST(req: Request, { params }: Ctx) {
  const family = findFamily((await params).code);
  if (!family) return fail("Семья с таким кодом не найдена", 404);
  const b = await body(req);
  if (!Array.isArray(b.tasks) || b.tasks.length === 0) return fail("Нет задач для сохранения");
  if (b.tasks.length > 12) return fail("Слишком много задач за раз");

  const tasks: Task[] = [];
  for (const raw of b.tasks as Record<string, unknown>[]) {
    const title = str(raw?.title, 120);
    const time = str(raw?.time, 5);
    const repeat = raw?.repeat === "once" ? "once" : "daily";
    const date = str(raw?.date, 10);
    if (!title) return fail("У одной из задач нет названия");
    if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(time)) return fail(`Проверьте время у задачи «${title}»`);
    if (repeat === "once" && !/^\d{4}-\d{2}-\d{2}$/.test(date)) return fail(`Укажите дату у задачи «${title}»`);
    const type = (TASK_TYPES as readonly string[]).includes(raw.type as string) ? (raw.type as TaskType) : "todo";
    tasks.push({
      id: newId(),
      familyCode: family.code,
      type,
      title,
      hint: str(raw.hint, 200),
      time,
      repeat,
      date: repeat === "once" ? date : null,
      urgent: typeof raw.urgent === "boolean" ? raw.urgent : type === "med",
      active: true,
      phrase: str(raw.phrase, 240),
      audioUrl: null,
      createdAt: new Date().toISOString(),
    });
  }

  const prepared = await Promise.all(tasks.map((t) => prepareTask(family, t)));
  tasks.forEach((t, i) => Object.assign(t, prepared[i]));
  mutate((db) => db.tasks.push(...tasks));
  return ok({ tasks }, 201);
}
