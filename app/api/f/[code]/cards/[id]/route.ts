import { fail, findFamily, ok } from "@/lib/api";
import { deleteAudio } from "@/lib/audio";
import { mutate, read } from "@/lib/store";

type Ctx = { params: Promise<{ code: string; id: string }> };

export async function DELETE(_req: Request, { params }: Ctx) {
  const { code, id } = await params;
  const family = findFamily(code);
  const card = family && read().cards.find((c) => c.id === id && c.familyCode === family.code);
  if (!card) return fail("Карточка не найдена", 404);
  deleteAudio(card.audioUrl);
  mutate((db) => {
    db.cards = db.cards.filter((c) => c.id !== id);
  });
  return ok({ deleted: true });
}
