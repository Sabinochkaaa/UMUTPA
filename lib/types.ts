export type Lang = "kk" | "ru" | "tr" | "en";
export type TaskType = "med" | "visit" | "todo";
export type EventStatus = "pending" | "reminded" | "done" | "snoozed" | "missed";

export interface Family {
  code: string;
  elderName: string;
  lang: Lang;
  tz: string;
  notes: string;
  lastSeenAt: string | null;
  missUrgentMin: number;
  missNormalMin: number;
  /** Демо-режим: пропуск через 20 секунд, повтор через 10. */
  demoMode: boolean;
  createdAt: string;
}

export interface Task {
  id: string;
  familyCode: string;
  type: TaskType;
  title: string;
  hint: string;
  /** Местное время семьи, "HH:MM". */
  time: string;
  repeat: "daily" | "once";
  /** Для repeat = "once": "YYYY-MM-DD" по местному времени семьи. */
  date: string | null;
  urgent: boolean;
  active: boolean;
  phrase: string;
  audioUrl: string | null;
  createdAt: string;
}

export interface TaskEvent {
  id: string;
  taskId: string;
  familyCode: string;
  /** Уникально вместе с taskId: повторная проверка не создаст второе событие. */
  scheduledAt: string;
  status: EventStatus;
  confirmedAt: string | null;
  confirmedBy: "button" | "voice" | "relative" | null;
  remindCount: number;
  lastRemindedAt: string | null;
  snoozeUntil: string | null;
  notified: string[];
  phoneOnline: boolean;
}

export interface PersonCard {
  id: string;
  familyCode: string;
  photo: string | null;
  name: string;
  relation: string;
  phrase: string;
  audioUrl: string | null;
  /** true, если audioUrl — запись голоса самого родственника, а не озвучка. */
  voiceRecorded?: boolean;
  createdAt: string;
}

export interface Db {
  families: Family[];
  tasks: Task[];
  events: TaskEvent[];
  cards: PersonCard[];
}
