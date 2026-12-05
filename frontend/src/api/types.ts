// Контракт API из ТЗ v4 («API: договорённость для троих»).
// Все поля в snake_case, время в ISO 8601 с часовым поясом, время задачи "HH:MM" в поясе семьи.

export type Lang = 'kk' | 'ru' | 'tr' | 'en'
export type UiLang = 'kk' | 'ru'
export type TaskType = 'med' | 'meeting' | 'task'
export type TaskIcon = 'pill' | 'doctor' | 'walk' | 'food' | 'water' | 'call' | 'sleep' | 'other'
export type EventStatus = 'pending' | 'reminded' | 'done' | 'snoozed' | 'missed'
export type ConfirmedBy = 'voice' | 'button' | 'relative'
export type PhoneStatus = 'online' | 'offline' | 'never'
export type VoiceId = 'matilda' | 'lily' | 'brian' | 'abyl'

/** Голос озвучки семьи (GET /api/voices). */
export interface Voice { id: VoiceId; name: string; gender: 'female' | 'male' }

export type Repeat =
  | { type: 'daily' }
  | { type: 'weekly'; days: number[] } // 1 = понедельник
  | { type: 'once'; date: string } // YYYY-MM-DD

export interface Relative {
  id: number
  name: string
  relation: string
  telegram_linked: boolean
  language: UiLang
  phone: string | null
  /** Почта для входа и писем вместо Telegram. */
  email?: string | null
  notify_order: number
}

export interface Family {
  id: number
  code: string
  elder_name: string
  elder_photo_url: string | null
  language: Lang
  tz: string
  notes: string
  elder_token: string
  last_seen_at: string | null
  phone_status: PhoneStatus
  miss_minutes_urgent: number
  miss_minutes_normal: number
  offline_minutes: number
  demo_mode: boolean
  /** Голос озвучки (id из GET /api/voices); старые ответы без поля — голос по умолчанию. */
  voice?: VoiceId
  relatives: Relative[]
  me: Relative
  /** Путь ICS-ленты расписания: /api/calendar/<токен>.ics */
  calendar_url?: string
  /** Почта близкого: расписание в календарь его телефона и письма-напоминания. */
  elder_email?: string | null
}

export interface Task {
  id: number
  type: TaskType
  icon: TaskIcon
  title: string
  hint: string
  photo_url: string | null
  time: string
  repeat: Repeat
  urgent: boolean
  active: boolean
  phrase: string
  repeat_phrase: string
  audio_url: string | null
}

export interface TaskEvent {
  id: number
  task_id: number
  scheduled_at: string
  status: EventStatus
  confirmed_at: string | null
  confirmed_by: ConfirmedBy | null
  confirmed_by_name: string | null
  reminded_count: number
  snoozed_until: string | null
  notified_names: string[]
  claimed_by_name: string | null
  task: Task
}

/** Строка расписания: задача в конкретный момент; event есть, если событие уже создано. */
export interface ScheduleItem {
  task: Task
  scheduled_at: string
  event: TaskEvent | null
}

export interface DraftTask {
  type: TaskType
  icon: TaskIcon
  title: string
  title_relative: string
  hint: string
  time: string
  repeat: Repeat
  urgent: boolean
  phrase: string
  repeat_phrase: string
  uncertain: ('title' | 'time' | 'repeat' | 'date' | 'hint')[]
}

export interface Draft {
  id: number
  status: 'pending' | 'accepted' | 'rejected'
  source_text: string
  tasks: DraftTask[]
  question: string
  options: string[]
  reply: string
  reply_lang: Lang
  first_reminder?: string | null
}

export interface DoneItem { task_id: number; title: string; scheduled: string; confirmed: string; by: ConfirmedBy | null; by_name: string | null; date: string; late?: boolean }
export interface MissedItem { task_id: number; title: string; scheduled: string; notified: string[]; date: string }
export interface DayBar { date: string; done: number; missed: number }
export interface Pattern { kind: 'missed_streak' | 'no_misses' | 'late' | 'offline'; task_id: number | null; title: string | null; count: number; detail: string }

export interface Report {
  period: 'day' | 'week'
  start: string
  end: string
  total: number
  done: DoneItem[]
  missed: MissedItem[]
  pending: number
  bars: DayBar[]
  days_without_misses: number
  missed_week: number
  patterns: Pattern[]
  summary: string | null
  disclaimer: string
  late?: number
}

export interface Card {
  id: number
  name: string
  relation: string
  phrase: string
  photo_url: string | null
  audio_url: string | null
  voice_recorded: boolean
  /** Видео-кружок родственника (до 15 с). */
  video_url?: string | null
  /** Своя карточка родственника: кружок он записывает сам. */
  relative_id?: number | null
}

export interface Today {
  items: ScheduleItem[]
  missed: TaskEvent[] // пропуски, на которые ещё никто не отреагировал
  next: ScheduleItem | null
  days_without_misses: number
  missed_week: number
}

// ---------- экран пожилого

export interface ElderEvent {
  id: number
  task_id: number
  type: TaskType
  icon: TaskIcon
  title: string
  phrase: string
  hint: string
  photo_url: string | null
  audio_url: string | null
  scheduled_at: string
  status: EventStatus
  play: boolean // сервер просит проиграть (новое или повтор)
  repeat: boolean // это повтор: звучит короткая фраза
  can_snooze: boolean
}

export interface ElderPoll {
  elder_name: string
  language: Lang
  tz: string
  now: string
  event: ElderEvent | null
  next: { time: string; title: string } | null
  done_today: { title: string; time: string }[]
  snoozed: { title: string; until: string }[]
  has_meds: boolean
  call: { name: string; phone: string } | null
  /** Семья включила карту: экран присылает местоположение. */
  geo?: boolean
  /** Вышел за домашнюю зону: на главном экране крупно «Не знаю, где я». */
  outside?: boolean
  /** Дело через 10 / 5 минут: экран один раз скажет это голосом. */
  soon?: ElderSoon | null
}
export interface ElderSoon { key: string; task_id: number; title: string; at: string; lead: number; text: string; audio_url: string | null }

export interface ElderVoiceResult {
  heard: string | null
  intent: 'done' | 'later' | 'ask_status' | 'no' | 'unclear'
  screen: 'done' | 'snoozed' | 'reminder' | 'check' | 'idle'
  answer: string
  answer_audio_url: string | null
}

export interface ElderCheck { text: string; audio_url: string | null }
export interface AuthResult { token: string; need_code?: false }
export interface NeedCode { need_code: true }
/** Код семьи верный: «Кто вы?» — выбрать себя или войти новым участником. */
export interface WhoResult { need_who: true; elder_name: string; relatives: { id: number; name: string; relation: string }[] }
/** Почта подтверждена, но ещё не привязана к семье. */
export interface EmailTicket { need_code: true; email_ticket: string }
export interface CodeLogin { code: string; relative_id?: number; name?: string; relation?: string; ui_language?: UiLang; email_ticket?: string }

/** «О себе»: фото и заметки о жизни близкого. */
export interface Memory {
  id: number
  album: string
  title: string
  text: string
  year: number | null
  photo_url: string | null
  audio_url: string | null
  author: string | null
  relative_id: number | null
  created_at: string
}
export interface MemoryInput {
  album?: string
  title?: string
  text?: string
  year?: number | null
  photo_url?: string | null
}

/** Карта: где близкий, домашняя зона, путь за 12 часов. */
export interface GeoPoint { lat: number; lng: number; accuracy: number; at: string; battery?: number | null }
export interface Geo {
  enabled: boolean
  home: { lat: number; lng: number; radius: number } | null
  last: GeoPoint | null
  inside: boolean | null
  track: GeoPoint[]
  /** Адрес дома: его видит прохожий на экране «Не знаю, где я». */
  home_address?: string
}
export interface GeoPatch { enabled?: boolean; home_lat?: number; home_lng?: number; radius?: number; clear_home?: boolean; home_address?: string }

/** «Не знаю, где я»: семья получила тревогу, экран показывает прохожему адрес и телефоны. */
export interface LostResult {
  notified: number
  elder_name: string
  home_address: string
  home: { lat: number; lng: number; radius: number } | null
  calls: { name: string; relation: string; phone: string }[]
}

/** Агент-собеседник на экране близкого: вопрос («какой сегодня день?») или разговор по воспоминаниям. */
export type CompanionMode = 'ask' | 'talk'
export interface CompanionTurn { who: 'elder' | 'agent'; text: string }
export interface CompanionResult {
  heard: string | null
  answer: string
  audio_url: string | null
  known: boolean
  topic: string
  distress: boolean
  lost?: boolean
  memory: { id: number; title: string; year: number | null; photo_url: string | null } | null
}
export interface Talk { at: string; mode: CompanionMode; said: string; answer: string; topic: string; known: boolean; distress: boolean }

/** Сводка для врача за 30 дней и «Ранние признаки». */
export interface InsightSignal { kind: string; text: string; before: number | null; now: number | null }
export interface Insights {
  start: string
  end: string
  tasks: { title: string; total: number; done: number; late: number; missed: number; rate: number }[] // rate — %
  total: number
  done: number
  late: number
  missed: number
  by_relative: number
  weeks: { start: string; total: number; done: number; missed: number; late: number; delay_min: number | null; questions: number; distress: number; outside: number }[]
  signals: InsightSignal[]
  frequent: { text: string; count: number }[]
  summary: string
  questions: string[]
  disclaimer: string
  ai: boolean
}
