import { body, fail, findFamily, ok, str, TASK_TYPES } from "@/lib/api";
import { prepareTask } from "@/lib/ai";
import { deleteAudio } from "@/lib/audio";
import { newEvent, phoneOnline } from "@/lib/schedule";
import { mutate, read } from "@/lib/store";
import type { TaskType } from "@/lib/types";

type Ctx = { params: Promise<{ code: string; id: string }> };

async function find(ctx: Ctx) {
  const { code, id } = await ctx.params;
  const family = findFamily(code);
  const task = family && read().tasks.find((t) => t.id === id && t.familyCode === family.code);
  return { family, task };
}

export async function PATCH(req: Request, ctx: Ctx) {
  const { family, task } = await find(ctx);
  if (!family || !task) return fail("Задача не найдена", 404);
  const b = await body(req);
  if (b.time !== undefined && !/^([01]\d|2[0-3]):[0-5]\d$/.test(str(b.time, 5))) {
    return fail("Укажите время в формате ЧЧ:ММ");
  }
  const title = str(b.title, 120) || task.title;
  const hint = typeof b.hint === "string" ? str(b.hint, 200) : task.hint;
  const newPhrase = str(b.phrase, 240);
  const textChanged = title !== task.title || hint !== task.hint;
  const phraseChanged = newPhrase !== "" && newPhrase !== task.phrase;

  mutate(() => {
    task.title = title;
    task.hint = hint;
    if (b.time !== undefined) task.time = str(b.time, 5);
    if ((TASK_TYPES as readonly string[]).includes(b.type as string)) task.type = b.type as TaskType;
    if (typeof b.urgent === "boolean") task.urgent = b.urgent;
    if (typeof b.active === "boolean") task.active = b.active;
  });

  // новая фраза или изменённая задача — заново фраза и озвучка
  if (phraseChanged || textChanged) {
    const r = await prepareTask(
      family,
      { ...task, phrase: phraseChanged ? newPhrase : task.phrase },
      { regeneratePhrase: textChanged && !phraseChanged }
    );
    mutate(() => Object.assign(task, r));
  }
  return ok({ task });
}

export async function DELETE(_req: Request, ctx: Ctx) {
  const { family, task } = await find(ctx);
  if (!family || !task) return fail("Задача не найдена", 404);
  deleteAudio(task.audioUrl);
  mutate((db) => {
    db.tasks = db.tasks.filter((t) => t.id !== task.id);
    db.events = db.events.filter((e) => e.taskId !== task.id);
  });
  return ok({ deleted: true });
}

/** «Напомнить сейчас»: событие создаётся немедленно, не дожидаясь времени по расписанию. */
export async function POST(_req: Request, ctx: Ctx) {
  const { family, task } = await find(ctx);
  if (!family || !task) return fail("Задача не найдена", 404);
  const now = new Date();
  const event = mutate((db) => {
    const ev = newEvent(task, now.toISOString(), phoneOnline(family, now));
    db.events.push(ev);
    return ev;
  });
  return ok({ event }, 201);
}
