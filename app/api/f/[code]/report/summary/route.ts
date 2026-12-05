import { fail, findFamily, ok } from "@/lib/api";
import { summarize } from "@/lib/ai";
import { buildReport } from "@/lib/report";
import { read } from "@/lib/store";

type Ctx = { params: Promise<{ code: string }> };

/** Вывод агента-отчётчика. Кэшируется, пока не изменились события. */
export async function GET(req: Request, { params }: Ctx) {
  const family = findFamily((await params).code);
  if (!family) return fail("Семья с таким кодом не найдена", 404);
  const lang = new URL(req.url).searchParams.get("lang") === "kk" ? "kk" : "ru";
  const report = buildReport(read(), family, 7, new Date());
  const result = await summarize(family, report.days, lang);
  return ok(result);
}
