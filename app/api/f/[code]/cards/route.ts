import { body, fail, findFamily, ok, str } from "@/lib/api";
import { prepareCard } from "@/lib/ai";
import { mutate, newId, read } from "@/lib/store";
import type { PersonCard } from "@/lib/types";

type Ctx = { params: Promise<{ code: string }> };

export async function GET(_req: Request, { params }: Ctx) {
  const family = findFamily((await params).code);
  if (!family) return fail("Семья с таким кодом не найдена", 404);
  const cards = read()
    .cards.filter((c) => c.familyCode === family.code)
    .sort((a, b) => a.createdAt.localeCompare(b.createdAt));
  return ok({ cards });
}

export async function POST(req: Request, { params }: Ctx) {
  const family = findFamily((await params).code);
  if (!family) return fail("Семья с таким кодом не найдена", 404);
  const b = await body(req);
  const name = str(b.name, 60);
  const relation = str(b.relation, 60);
  if (!name || !relation) return fail("Укажите имя и кем человек приходится");
  let photo: string | null = null;
  if (typeof b.photo === "string" && b.photo) {
    if (!/^data:image\/(jpeg|png|webp);base64,/.test(b.photo)) return fail("Фото должно быть JPEG, PNG или WebP");
    if (b.photo.length > 400_000) return fail("Фото слишком большое. Выберите снимок поменьше");
    photo = b.photo;
  }
  const card: PersonCard = {
    id: newId(),
    familyCode: family.code,
    photo,
    name,
    relation,
    phrase: str(b.phrase, 200) || `${name}, ${relation}`,
    audioUrl: null,
    voiceRecorded: false,
    createdAt: new Date().toISOString(),
  };
  card.audioUrl = await prepareCard(family, card);
  mutate((db) => db.cards.push(card));
  return ok({ card }, 201);
}
