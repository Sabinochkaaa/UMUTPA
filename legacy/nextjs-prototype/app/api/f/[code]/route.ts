import { body, fail, findFamily, LANGS, ok, str } from "@/lib/api";
import { phoneOnline } from "@/lib/schedule";
import { mutate } from "@/lib/store";
import type { Lang } from "@/lib/types";

type Ctx = { params: Promise<{ code: string }> };

export async function GET(_req: Request, { params }: Ctx) {
  const family = findFamily((await params).code);
  if (!family) return fail("Семья с таким кодом не найдена", 404);
  return ok({ family, phoneOnline: phoneOnline(family, new Date()) });
}

export async function PATCH(req: Request, { params }: Ctx) {
  const family = findFamily((await params).code);
  if (!family) return fail("Семья с таким кодом не найдена", 404);
  const b = await body(req);
  mutate(() => {
    if (typeof b.elderName === "string" && str(b.elderName, 60)) family.elderName = str(b.elderName, 60);
    if ((LANGS as readonly string[]).includes(b.lang as string)) family.lang = b.lang as Lang;
    if (typeof b.notes === "string") family.notes = str(b.notes, 500);
    if (typeof b.demoMode === "boolean") family.demoMode = b.demoMode;
    for (const k of ["missUrgentMin", "missNormalMin"] as const) {
      const n = Number(b[k]);
      if (b[k] !== undefined && Number.isFinite(n) && n >= 1 && n <= 720) family[k] = Math.round(n);
    }
  });
  return ok({ family });
}
