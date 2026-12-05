import { fail, findFamily, ok } from "@/lib/api";
import { buildReport } from "@/lib/report";
import { tick } from "@/lib/schedule";
import { mutate, read } from "@/lib/store";

type Ctx = { params: Promise<{ code: string }> };

export async function GET(req: Request, { params }: Ctx) {
  const family = findFamily((await params).code);
  if (!family) return fail("Семья с таким кодом не найдена", 404);
  const daysParam = Number(new URL(req.url).searchParams.get("days"));
  const days = Number.isFinite(daysParam) && daysParam >= 1 && daysParam <= 31 ? Math.round(daysParam) : 7;
  const now = new Date();
  mutate((db) => tick(db, family, now));
  return ok(buildReport(read(), family, days, now));
}
