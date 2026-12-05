import { deleteAudio, saveAudio } from "../audio";
import type { Family, PersonCard, Task } from "../types";
import { makePhrase } from "./reminder";
import { synthesize } from "./voice";

/**
 * Готовит задачу к напоминанию: фраза (если родственник не написал свою) и аудиофайл.
 * Вызывается при сохранении задачи. В момент напоминания модель и озвучка уже не нужны.
 */
export async function prepareTask(
  family: Pick<Family, "elderName" | "lang" | "notes">,
  task: Pick<Task, "type" | "title" | "hint" | "phrase" | "audioUrl">,
  opts: { regeneratePhrase?: boolean; keepOldAudio?: boolean } = {}
): Promise<{ phrase: string; audioUrl: string | null }> {
  const phrase = opts.regeneratePhrase || !task.phrase ? (await makePhrase(family, task)).phrase : task.phrase;
  const audio = await synthesize(phrase, family.lang);
  if (audio) {
    deleteAudio(task.audioUrl);
    return { phrase, audioUrl: saveAudio(audio, "audio/mpeg") };
  }
  // озвучка не удалась: старый файл годится, только если фраза та же
  if (opts.keepOldAudio && phrase === task.phrase) return { phrase, audioUrl: task.audioUrl };
  deleteAudio(task.audioUrl);
  return { phrase, audioUrl: null };
}

/** Озвучка фразы карточки «Кто это?», если родственник не записал свой голос. */
export async function prepareCard(family: Pick<Family, "lang">, card: Pick<PersonCard, "phrase" | "audioUrl">): Promise<string | null> {
  if (card.audioUrl) return card.audioUrl;
  const audio = await synthesize(card.phrase, family.lang);
  return audio ? saveAudio(audio, "audio/mpeg") : null;
}
