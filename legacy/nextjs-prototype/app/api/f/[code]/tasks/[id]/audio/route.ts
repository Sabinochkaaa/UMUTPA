import { fail, findFamily, ok } from "@/lib/api";
import { prepareTask } from "@/lib/ai";
import { mutate, read } from "@/lib/store";

type Ctx = { params: Promise<{ code: string; id: string }> };

/** Озвучить фразу задачи заново, не меняя её. */
export async function POST(_req: Request, { params }: Ctx) {
  const { code, id } = await params;
  const family = findFamily(code);
  const task = family && read().tasks.find((t) => t.id === id && t.familyCode === family.code);
  if (!family || !task) return fail("Задача не найдена", 404);
  const r = await prepareTask(family, task, { keepOldAudio: true });
  mutate(() => Object.assign(task, r));
  if (!r.audioUrl) return fail("Озвучка сейчас недоступна. На телефоне прозвучит голос браузера.", 503);
  return ok({ task });
}
