import { fail, findFamily, ok } from "@/lib/api";
import { answerText, synthesize, transcribe, understandReply } from "@/lib/ai";
import { audioExt } from "@/lib/ai/voice";
import { saveAudio } from "@/lib/audio";
import { activeEvent, snoozeMs } from "@/lib/schedule";
import { mutate, read } from "@/lib/store";
import { localParts } from "@/lib/time";

type Ctx = { params: Promise<{ code: string }> };

/**
 * Голосовой ответ пожилого человека с экрана.
 * Речь → текст → намерение (модель) → действие и ответ (код, по событиям в базе).
 * Непонятный ответ задачу не закрывает.
 */
export async function POST(req: Request, { params }: Ctx) {
  const family = findFamily((await params).code);
  if (!family) return fail("Семья с таким кодом не найдена", 404);

  let form: FormData;
  try {
    form = await req.formData();
  } catch {
    return fail("Нет записи");
  }
  const file = form.get("audio");
  if (!(file instanceof Blob) || file.size === 0) return fail("Нет записи");
  if (file.size > 5_000_000) return fail("Запись слишком длинная");
  if (!audioExt(file.type)) return fail("Неподдерживаемый формат записи");

  const text = await transcribe(Buffer.from(await file.arrayBuffer()), file.type, family.lang);
  const now = new Date();
  const db = read();
  const ev = activeEvent(db, family, now);
  const today = localParts(now, family.tz).date;
  const tasks = db.tasks.filter((t) => t.familyCode === family.code && t.active);

  let kind: Parameters<typeof answerText>[1] = "unclear";
  let title: string | undefined;
  let at: string | undefined;
  let action: "done" | "snooze" | null = null;

  if (text) {
    const r = await understandReply({ utterance: text, activeTaskId: ev?.taskId ?? null, tasks });
    if (r.intent === "done" && ev) {
      kind = "done";
      action = "done";
    } else if (r.intent === "later" && ev) {
      kind = "later";
      action = "snooze";
    } else if (r.intent === "ask_status" && r.taskId) {
      const task = tasks.find((t) => t.id === r.taskId);
      title = task?.title;
      const doneEv = db.events
        .filter((e) => e.taskId === r.taskId && e.status === "done" && e.confirmedAt)
        .filter((e) => localParts(new Date(e.confirmedAt as string), family.tz).date === today)
        .sort((a, b) => (b.confirmedAt as string).localeCompare(a.confirmedAt as string))[0];
      if (doneEv) {
        kind = "status_done";
        at = localParts(new Date(doneEv.confirmedAt as string), family.tz).time;
      } else {
        // нет отметки — не утверждаем, что не принято, а говорим «пока не отмечено»
        kind = "status_none";
      }
    }
  }

  if (action && ev) {
    mutate(() => {
      if (action === "done" && ev.status !== "done") {
        ev.status = "done";
        ev.confirmedAt = now.toISOString();
        ev.confirmedBy = "voice";
      } else if (action === "snooze" && ev.status !== "done" && ev.status !== "missed") {
        ev.status = "snoozed";
        ev.snoozeUntil = new Date(now.getTime() + snoozeMs(family)).toISOString();
      }
    });
  }

  const answer = answerText(family.lang, kind, { title, at });
  // ответ составлен по базе, поэтому озвучивается на лету; если не успели — экран покажет текст и скажет голосом браузера
  const audio = await synthesize(answer, family.lang, 8_000);
  return ok({
    heard: text,
    kind,
    action,
    answer,
    answerAudioUrl: audio ? saveAudio(audio, "audio/mpeg") : null,
  });
}
