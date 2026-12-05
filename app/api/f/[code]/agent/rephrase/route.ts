import { fail, findFamily, ok } from "@/lib/api";
import { prepareCard, prepareTask } from "@/lib/ai";
import { deleteAudio } from "@/lib/audio";
import { mutate, read } from "@/lib/store";

type Ctx = { params: Promise<{ code: string }> };

/**
 * Пересоставить фразы и озвучку всех задач, например после смены языка пожилого человека.
 * Записи голоса родственников в карточках не трогаются.
 */
export async function POST(_req: Request, { params }: Ctx) {
  const family = findFamily((await params).code);
  if (!family) return fail("Семья с таким кодом не найдена", 404);
  const db = read();
  const tasks = db.tasks.filter((t) => t.familyCode === family.code);
  const cards = db.cards.filter((c) => c.familyCode === family.code && !c.voiceRecorded);

  const [taskResults, cardResults] = await Promise.all([
    Promise.all(tasks.map((t) => prepareTask(family, t, { regeneratePhrase: true }))),
    Promise.all(
      cards.map((c) => {
        deleteAudio(c.audioUrl);
        return prepareCard(family, { phrase: c.phrase, audioUrl: null });
      })
    ),
  ]);
  mutate(() => {
    tasks.forEach((t, i) => Object.assign(t, taskResults[i]));
    cards.forEach((c, i) => (c.audioUrl = cardResults[i]));
  });
  return ok({ tasks: tasks.length, withAudio: taskResults.filter((r) => r.audioUrl).length });
}
