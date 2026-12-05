import { body, fail, LANGS, ok, str } from "@/lib/api";
import { mutate, newFamilyCode } from "@/lib/store";
import { isValidTz } from "@/lib/time";
import type { Family, Lang } from "@/lib/types";

export async function POST(req: Request) {
  const b = await body(req);
  const elderName = str(b.elderName, 60);
  if (!elderName) return fail("Укажите, как обращаться к пожилому человеку");
  const lang = (LANGS as readonly string[]).includes(b.lang as string) ? (b.lang as Lang) : "kk";
  const tz = isValidTz(str(b.tz, 60)) && str(b.tz, 60) ? str(b.tz, 60) : "Asia/Almaty";
  const family = mutate((db) => {
    const f: Family = {
      code: newFamilyCode(db),
      elderName,
      lang,
      tz,
      notes: "",
      lastSeenAt: null,
      missUrgentMin: 15,
      missNormalMin: 30,
      demoMode: false,
      createdAt: new Date().toISOString(),
    };
    db.families.push(f);
    return f;
  });
  return ok({ family }, 201);
}
