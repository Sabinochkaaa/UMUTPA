import { fail, findFamily, ok } from "@/lib/api";
import { audioExt } from "@/lib/ai/voice";
import { deleteAudio, saveAudio } from "@/lib/audio";
import { mutate, read } from "@/lib/store";

type Ctx = { params: Promise<{ code: string; id: string }> };

/** Голос близкого: запись самого родственника становится озвучкой карточки «Кто это?». */
export async function POST(req: Request, { params }: Ctx) {
  const { code, id } = await params;
  const family = findFamily(code);
  const card = family && read().cards.find((c) => c.id === id && c.familyCode === family.code);
  if (!family || !card) return fail("Карточка не найдена", 404);
  let form: FormData;
  try {
    form = await req.formData();
  } catch {
    return fail("Нет записи");
  }
  const file = form.get("audio");
  if (!(file instanceof Blob) || file.size === 0) return fail("Нет записи");
  if (file.size > 3_000_000) return fail("Запись слишком длинная: до 30 секунд");
  if (!audioExt(file.type)) return fail("Запишите голос в формате MP3, M4A, WebM, OGG или WAV");
  const url = saveAudio(Buffer.from(await file.arrayBuffer()), file.type);
  mutate(() => {
    deleteAudio(card.audioUrl);
    card.audioUrl = url;
    card.voiceRecorded = true;
  });
  return ok({ card });
}
