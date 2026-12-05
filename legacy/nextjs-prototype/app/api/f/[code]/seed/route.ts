import { fail, findFamily, ok } from "@/lib/api";
import { prepareCard, prepareTask } from "@/lib/ai";
import { templatePhrase } from "@/lib/phrase";
import { mutate, newId, read } from "@/lib/store";
import { addDays, localParts, zonedToUtc } from "@/lib/time";
import type { PersonCard, Task, TaskEvent, TaskType } from "@/lib/types";

type Ctx = { params: Promise<{ code: string }> };

const TASKS: Record<string, [TaskType, string, string, string][]> = {
  kk: [
    ["med", "қан қысымының дәрісін ішу", "Ақ қорап ас үйде тұр", "09:00"],
    ["todo", "таңғы ас ішу", "", "09:30"],
    ["todo", "аулада серуендеу", "Жылы киініңіз", "12:00"],
    ["med", "кешкі дәріні ішу", "Көк қорап тумбочкада", "20:00"],
  ],
  ru: [
    ["med", "выпить таблетку от давления", "Белая коробка на кухне", "09:00"],
    ["todo", "позавтракать", "", "09:30"],
    ["todo", "погулять во дворе", "Оденьтесь теплее", "12:00"],
    ["med", "выпить вечернее лекарство", "Синяя коробка на тумбочке", "20:00"],
  ],
};

const CARDS: Record<string, [string, string, string][]> = {
  kk: [
    ["Айгүл", "қызыңыз", "Бұл Айгүл, сіздің қызыңыз. Ол Астанада тұрады."],
    ["Данияр", "немереңіз", "Бұл Данияр, сіздің немереңіз. Ол мектепте оқиды."],
    ["Сәуле", "көршіңіз", "Бұл Сәуле, көршіңіз. Ол сізге жиі келіп тұрады."],
  ],
  ru: [
    ["Айгуль", "ваша дочь", "Это Айгуль, ваша дочь. Она живёт в Астане."],
    ["Данияр", "ваш внук", "Это Данияр, ваш внук. Он учится в школе."],
    ["Сауле", "ваша соседка", "Это Сауле, ваша соседка. Она часто к вам заходит."],
  ],
};

/**
 * Демо-данные: расписание, три карточки и события за прошлую неделю.
 * Вечернее лекарство пропущено три последних дня, чтобы отчёту было что заметить.
 * Все имена вымышленные.
 */
export async function POST(_req: Request, { params }: Ctx) {
  const family = findFamily((await params).code);
  if (!family) return fail("Семья с таким кодом не найдена", 404);
  const lang = family.lang === "kk" ? "kk" : "ru";
  const now = new Date();
  const today = localParts(now, family.tz).date;

  const counts = mutate((db) => {
    if (db.tasks.some((t) => t.familyCode === family.code)) return null;
    const tasks: Task[] = TASKS[lang].map(([type, title, hint, time]) => ({
      id: newId(),
      familyCode: family.code,
      type,
      title,
      hint,
      time,
      repeat: "daily",
      date: null,
      urgent: type === "med",
      active: true,
      phrase: templatePhrase(family.lang, family.elderName, title, hint),
      audioUrl: null,
      createdAt: zonedToUtc(addDays(today, -8), "00:00", family.tz).toISOString(),
    }));
    db.tasks.push(...tasks);

    const events: TaskEvent[] = [];
    for (let d = 7; d >= 0; d--) {
      const date = addDays(today, -d);
      tasks.forEach((task, i) => {
        const scheduled = zonedToUtc(date, task.time, family.tz);
        if (scheduled > now) return;
        // сегодняшние события последнего часа оставляем живой проверке расписания
        if (d === 0 && now.getTime() - scheduled.getTime() < 60 * 60_000) return;
        const missed = (i === 3 && d <= 3) || (i === 2 && d === 5);
        const confirmed = new Date(scheduled.getTime() + (3 + ((d + i) % 6)) * 60_000);
        events.push({
          id: newId(),
          taskId: task.id,
          familyCode: family.code,
          scheduledAt: scheduled.toISOString(),
          status: missed ? "missed" : "done",
          confirmedAt: missed ? null : confirmed.toISOString(),
          confirmedBy: missed ? null : "button",
          remindCount: missed ? 3 : 1,
          lastRemindedAt: scheduled.toISOString(),
          snoozeUntil: null,
          notified: [],
          phoneOnline: true,
        });
      });
    }
    db.events.push(...events);

    const cards: PersonCard[] = CARDS[lang].map(([name, relation, phrase], i) => ({
      id: newId(),
      familyCode: family.code,
      photo: null,
      name,
      relation,
      phrase,
      audioUrl: null,
      createdAt: new Date(now.getTime() + i).toISOString(),
    }));
    db.cards.push(...cards);
    return { tasks: tasks.length, events: events.length, cards: cards.length };
  });

  if (!counts) return fail("Демо-данные добавляются только в пустое расписание", 409);

  // фразы от агента и озвучка: параллельно, чтобы демо было готово за несколько секунд
  const db = read();
  const tasks = db.tasks.filter((t) => t.familyCode === family.code);
  const cards = db.cards.filter((c) => c.familyCode === family.code);
  const [tr, cr] = await Promise.all([
    Promise.all(tasks.map((t) => prepareTask(family, t, { regeneratePhrase: true }))),
    Promise.all(cards.map((c) => prepareCard(family, c))),
  ]);
  mutate(() => {
    tasks.forEach((t, i) => Object.assign(t, tr[i]));
    cards.forEach((c, i) => (c.audioUrl = cr[i]));
  });
  return ok(counts, 201);
}
