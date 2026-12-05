import { newId } from "./store";
import { localParts, zonedToUtc } from "./time";
import type { Db, Family, Task, TaskEvent } from "./types";

const OPEN: TaskEvent["status"][] = ["pending", "reminded", "snoozed"];

export function missLimitMs(family: Family, task: Task | undefined): number {
  if (family.demoMode) return 20_000;
  const min = task?.urgent ? family.missUrgentMin : family.missNormalMin;
  return min * 60_000;
}

export function repeatMs(family: Family): number {
  return family.demoMode ? 10_000 : 5 * 60_000;
}

export function snoozeMs(family: Family): number {
  return family.demoMode ? 15_000 : 10 * 60_000;
}

export function phoneOnline(family: Family, now: Date): boolean {
  if (!family.lastSeenAt) return false;
  return now.getTime() - new Date(family.lastSeenAt).getTime() < 60_000;
}

/**
 * Проверка расписания одной семьи: создаёт события, у которых пришло время,
 * и помечает пропущенные. Вызывается при опросе с экрана пожилого человека,
 * при открытии кабинета и (позже) серверной задачей раз в минуту.
 * Возвращает события, которые только что стали пропущенными.
 */
export function tick(db: Db, family: Family, now: Date): TaskEvent[] {
  const today = localParts(now, family.tz).date;
  const online = phoneOnline(family, now);

  for (const task of db.tasks) {
    if (task.familyCode !== family.code || !task.active) continue;
    if (task.repeat === "once" && task.date !== today) continue;
    const scheduled = zonedToUtc(today, task.time, family.tz);
    if (scheduled > now) continue;
    // задача, созданная после своего времени, сегодня не срабатывает
    if (scheduled < new Date(task.createdAt)) continue;
    const scheduledAt = scheduled.toISOString();
    if (db.events.some((e) => e.taskId === task.id && e.scheduledAt === scheduledAt)) continue;
    db.events.push(newEvent(task, scheduledAt, online));
  }

  const justMissed: TaskEvent[] = [];
  for (const ev of db.events) {
    if (ev.familyCode !== family.code || !OPEN.includes(ev.status)) continue;
    const task = db.tasks.find((t) => t.id === ev.taskId);
    const from = new Date(ev.snoozeUntil ?? ev.scheduledAt).getTime();
    if (now.getTime() - from > missLimitMs(family, task)) {
      ev.status = "missed";
      ev.phoneOnline = online;
      justMissed.push(ev);
    }
  }
  return justMissed;
}

export function newEvent(task: Task, scheduledAt: string, online: boolean): TaskEvent {
  return {
    id: newId(),
    taskId: task.id,
    familyCode: task.familyCode,
    scheduledAt,
    status: "pending",
    confirmedAt: null,
    confirmedBy: null,
    remindCount: 0,
    lastRemindedAt: null,
    snoozeUntil: null,
    notified: [],
    phoneOnline: online,
  };
}

/** Событие, которое сейчас нужно показать пожилому человеку. */
export function activeEvent(db: Db, family: Family, now: Date): TaskEvent | undefined {
  return db.events
    .filter((e) => e.familyCode === family.code)
    .filter(
      (e) =>
        e.status === "pending" ||
        e.status === "reminded" ||
        (e.status === "snoozed" && e.snoozeUntil !== null && new Date(e.snoozeUntil) <= now)
    )
    .sort((a, b) => a.scheduledAt.localeCompare(b.scheduledAt))[0];
}
