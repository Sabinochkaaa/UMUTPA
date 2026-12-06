// Демо-сервер в браузере (VITE_API_MOCK=1). Повторяет контракт API и правила
// дежурного упрощённо, чтобы интерфейс можно было показывать без бэкенда.
// Данные из «Структуры и контента», раздел 10. Хранятся в localStorage:
// кабинет и экран пожилого в разных вкладках видят одно и то же.

import type { Api } from './index'
import { ApiError } from './errors'
import type {
  Card, Draft, DraftTask, Geo, Memory, Family, Relative, Report, ScheduleItem, Task, TaskEvent, TaskIcon,
  TaskType, Today, ElderEvent, Pattern, Voice, Talk,
} from './types'
import { addDays, dateKey, localParts, zonedToUtc, weekdayIso } from '../lib/time'
import kkDict from '../i18n/kk.json'
import ruDict from '../i18n/ru.json'

const KEY = 'umutpa.mock.v1'
const TOKEN = 'demo-elder-7K2Q9M-c2VjcmV0LXRva2Vu'
const CODE = '7K2Q9M'

interface MEvent extends Omit<TaskEvent, 'task' | 'notified_names' | 'claimed_by_name'> {
  notified: number[]
  claimed_by: number | null
  notified_at: string | null
  play_pending: boolean
  snooze_count: number
}
interface State {
  v: 1
  family: Omit<Family, 'relatives' | 'me' | 'phone_status'>
  relatives: Relative[]
  me: number
  tasks: Task[]
  events: MEvent[]
  cards: Card[]
  memories?: Memory[]
  geo?: Geo
  talks?: Talk[]
  drafts: Draft[]
  seq: number
}

// ---------------------------------------------------------------- демо-данные

const kkTasks: [TaskType, TaskIcon, string, string, string, boolean, string][] = [
  // type, icon, title, time, hint, urgent, phrase
  ['med', 'pill', 'Қысым дәрісі', '09:00', 'Ақ қорап асүйде', true, 'Сәуле апа, қысым дәрісін ішетін уақыт болды. Ақ қорап асүйде.'],
  ['task', 'water', 'Су ішу', '11:00', '', false, 'Сәуле апа, бір стақан су ішіңізші.'],
  ['task', 'food', 'Түскі ас', '13:00', '', false, 'Сәуле апа, түскі ас уақыты болды.'],
  ['task', 'water', 'Су ішу', '16:00', '', false, 'Сәуле апа, бір стақан су ішіңізші.'],
  ['task', 'walk', 'Серуен', '17:00', 'Айгүлмен бірге', false, 'Сәуле апа, серуендейтін уақыт. Пальтоңызды киіңіз.'],
  ['med', 'pill', 'Кешкі дәрі', '21:00', 'Көк қорап тумбочкада', true, 'Сәуле апа, кешкі дәріні ішетін уақыт. Көк қорап тумбочкада.'],
]
const REPEAT_PHRASE: Partial<Record<TaskIcon, string>> = {
  pill: 'Сәуле апа, дәрі күтіп тұр.',
  water: 'Сәуле апа, су күтіп тұр.',
}

function seed(): State {
  const tz = 'Asia/Almaty'
  const now = new Date()
  const today = localParts(now, tz).date
  let seq = 100
  const id = () => ++seq
  const tasks: Task[] = kkTasks.map(([type, icon, title, time, hint, urgent, phrase], i) => ({
    id: i + 1, type, icon, title, time, hint, urgent, active: true, phrase,
    repeat_phrase: REPEAT_PHRASE[icon] ?? `Сәуле апа, ${title.toLowerCase()} күтіп тұр.`,
    audio_url: null, photo_url: i === 0 ? '/demo/pill-box.webp' : null, repeat: { type: 'daily' },
  }))
  // терапевт — ближайшая среда
  let wed = addDays(today, 1)
  while (weekdayIso(wed) !== 3) wed = addDays(wed, 1)
  tasks.push({
    id: 7, type: 'meeting', icon: 'doctor', title: 'Терапевт', time: '15:00', hint: 'Емхана №4, 12-кабинет',
    urgent: false, active: true, phrase: 'Сәуле апа, бүгін сағат үште дәрігерге барасыз. Айгүл келеді.',
    repeat_phrase: 'Сәуле апа, дәрігерге бару уақыты.', audio_url: null, photo_url: null,
    repeat: { type: 'once', date: wed },
  })

  const events: MEvent[] = []
  const lastEvening = zonedToUtc(today, '21:00', tz) <= now ? today : addDays(today, -1)
  for (let back = 6; back >= 0; back--) {
    const day = addDays(today, -back)
    const idx = 6 - back
    for (const t of tasks) {
      if (!occursOn(t, day)) continue
      const at = zonedToUtc(day, t.time, tz)
      if (at > now) continue
      const e: MEvent = {
        id: id(), task_id: t.id, scheduled_at: at.toISOString(), status: 'done', confirmed_at: null,
        confirmed_by: 'button', confirmed_by_name: null, reminded_count: 1, snoozed_until: null,
        notified: [], claimed_by: null, notified_at: null, play_pending: false, snooze_count: 0,
      }
      const plus = (m: number) => new Date(at.getTime() + m * 60000).toISOString()
      const wd = weekdayIso(day)
      if (t.id === 1) { e.confirmed_at = plus([2, 5, 20, 7, 3, 12, 5][idx]); e.confirmed_by = idx === 1 || idx === 4 ? 'voice' : 'button' }
      else if (t.id === 2 || t.id === 4) { if (idx === 0 || idx === 3) e.status = 'missed'; else e.confirmed_at = plus(10) }
      else if (t.id === 3) e.confirmed_at = plus(10)
      else if (t.id === 5) {
        if (wd === 2 || wd === 4) { e.status = 'missed'; e.notified = [1] }
        else if (wd === 6) { e.confirmed_at = plus(40); e.confirmed_by = 'relative'; e.confirmed_by_name = 'Ерлан' }
        else { e.confirmed_at = plus(8); e.confirmed_by = 'voice' }
      } else if (t.id === 6) {
        const lag = Math.round((Date.parse(lastEvening) - Date.parse(day)) / 86400000)
        if (lag <= 2) { e.status = 'missed'; e.reminded_count = 2; e.notified = lag === 1 ? [1, 2] : [1]; e.claimed_by = lag === 0 ? 1 : null }
        else e.confirmed_at = plus(6)
      }
      if (e.status === 'missed') { e.confirmed_at = null; e.confirmed_by = null; e.notified_at = plus(15) }
      events.push(e)
    }
  }
  return {
    v: 1,
    family: {
      id: 1, code: CODE, elder_name: 'Сәуле апа', elder_photo_url: '/demo/saule.webp', language: 'kk', tz,
      notes: 'нашар естиді, баяу сөйлеңіз; апа деп атаймыз', elder_token: TOKEN, last_seen_at: null,
      miss_minutes_urgent: 15, miss_minutes_normal: 30, offline_minutes: 5, demo_mode: true, voice: 'matilda',
    },
    relatives: [
      { id: 1, name: 'Айгүл', relation: 'daughter', telegram_linked: true, language: 'kk', phone: '+77000000001', notify_order: 1 },
      { id: 2, name: 'Ерлан', relation: 'son', telegram_linked: true, language: 'ru', phone: '+77000000002', notify_order: 2 },
    ],
    me: 1,
    tasks,
    events,
    cards: [
      { id: 1, name: 'Айгүл', relation: 'daughter', phrase: 'Айгүл, сіздің қызыңыз. Астанада тұрады.', photo_url: '/demo/aigul.webp', audio_url: null, voice_recorded: true },
      { id: 2, name: 'Ерлан', relation: 'son', phrase: 'Ерлан, сіздің ұлыңыз. Алматыда тұрады.', photo_url: '/demo/erlan.webp', audio_url: null, voice_recorded: false },
      { id: 3, name: 'Дана', relation: 'granddaughter', phrase: 'Дана, сіздің немереңіз. Мектепте оқиды.', photo_url: '/demo/dana.webp', audio_url: null, voice_recorded: false },
      { id: 4, name: 'Гүлнар', relation: 'neighbor', phrase: 'Гүлнар, сіздің көршіңіз. Қарсы пәтерде тұрады.', photo_url: '/demo/gulnar.webp', audio_url: null, voice_recorded: false },
    ],
    memories: [
      { id: 1, album: 'Отбасы', title: 'Үйлену тойы', text: 'Бұл сіз бен Мұрат ата, Шымкент. Сол күні жаңбыр жауды, бірақ бәрі көңілді болды.', year: 1972,
        photo_url: '/demo/aigul.webp', audio_url: null, author: 'Айгүл', relative_id: 1, created_at: new Date().toISOString() },
      { id: 2, album: 'Жұмыс', title: 'Мұғалім', text: 'Сіз 30 жыл мектепте орыс тілінен сабақ бердіңіз. Шәкірттеріңіз әлі хабарласады.', year: 1980,
        photo_url: null, audio_url: null, author: 'Ерлан', relative_id: 2, created_at: new Date().toISOString() },
    ],
    drafts: [],
    seq,
  }
}

// ---------------------------------------------------------------- хранилище

function load(): State {
  try {
    const raw = localStorage.getItem(KEY)
    if (raw) return JSON.parse(raw) as State
  } catch { /* повреждено — пересоздаём */ }
  const s = seed()
  localStorage.setItem(KEY, JSON.stringify(s))
  return s
}
function save(s: State) { localStorage.setItem(KEY, JSON.stringify(s)) }

export function resetMock() { localStorage.removeItem(KEY) }

async function run<T>(fn: (s: State, now: Date) => T, write = true): Promise<T> {
  await new Promise((r) => setTimeout(r, 120)) // похоже на сеть
  const s = load()
  const now = new Date()
  tick(s, now)
  const out = fn(s, now)
  if (write) save(s)
  // JSON, а не structuredClone: тела запросов бывают реактивными прокси Vue
  return out === undefined ? out : (JSON.parse(JSON.stringify(out)) as T)
}

const nid = (s: State) => ++s.seq
// Демо-карта: прогулка по Алматы, дом — у парка
function mockGeo(): Geo {
  const home = { lat: 43.2389, lng: 76.8897, radius: 300 }
  const now = Date.now()
  const path: [number, number][] = [[0, 0], [0.0006, 0.0004], [0.0012, 0.0011], [0.0019, 0.0016], [0.0025, 0.0024], [0.0031, 0.0035], [0.0036, 0.0041]]
  const track = path.map(([a, b], i) => ({ lat: home.lat + a, lng: home.lng + b, accuracy: 18, at: new Date(now - (path.length - i) * 4 * 60_000).toISOString(), battery: 64 - i }))
  return { enabled: true, home, last: track[track.length - 1], inside: false, track }
}

const notFound = () => new ApiError(404, 'not found')

// ---------------------------------------------------------------- расписание и дежурный

function occursOn(t: Task, day: string): boolean {
  if (!t.active) return false
  const r = t.repeat
  if (r.type === 'daily') return true
  if (r.type === 'weekly') return r.days.includes(weekdayIso(day))
  return r.date === day
}

const missMs = (s: State, t: Task) =>
  s.family.demo_mode ? 20_000 : (t.urgent ? s.family.miss_minutes_urgent : s.family.miss_minutes_normal) * 60_000
const start = (e: MEvent) => Date.parse(e.snoozed_until ?? e.scheduled_at)

function tick(s: State, now: Date) {
  const tz = s.family.tz
  const today = localParts(now, tz).date
  for (const t of s.tasks) {
    if (!occursOn(t, today)) continue
    const at = zonedToUtc(today, t.time, tz)
    const age = now.getTime() - at.getTime()
    if (age < 0 || age > 10 * 60_000) continue
    if (s.events.some((e) => e.task_id === t.id && e.scheduled_at === at.toISOString())) continue
    s.events.push(newEvent(s, t, at))
  }
  for (const e of s.events) {
    const t = s.tasks.find((x) => x.id === e.task_id)
    if (!t) continue
    const elapsed = now.getTime() - start(e)
    if (elapsed < 0) continue
    if (e.status === 'snoozed') { e.status = 'reminded'; e.play_pending = true; e.reminded_count++; e.snoozed_until = new Date(now).toISOString(); continue }
    if (e.status === 'pending' || e.status === 'reminded') {
      const miss = missMs(s, t)
      if (elapsed >= miss) {
        e.status = 'missed'
        const first = [...s.relatives].sort((a, b) => a.notify_order - b.notify_order)[0]
        if (first) { e.notified = [first.id]; e.notified_at = now.toISOString() }
      } else if (e.status === 'reminded' && elapsed >= miss / 2 && e.reminded_count < 2) {
        e.reminded_count++
        e.play_pending = true
      }
    }
  }
}

function newEvent(s: State, t: Task, at: Date): MEvent {
  return {
    id: nid(s), task_id: t.id, scheduled_at: at.toISOString(), status: 'pending', confirmed_at: null,
    confirmed_by: null, confirmed_by_name: null, reminded_count: 0, snoozed_until: null, notified: [],
    claimed_by: null, notified_at: null, play_pending: false, snooze_count: 0,
  }
}

function view(s: State, e: MEvent): TaskEvent {
  const names = (ids: number[]) => ids.map((i) => s.relatives.find((r) => r.id === i)?.name).filter(Boolean) as string[]
  const { notified, claimed_by, notified_at: _na, play_pending: _p, snooze_count: _sc, ...rest } = e
  return {
    ...rest,
    task: s.tasks.find((t) => t.id === e.task_id)!,
    notified_names: names(notified),
    claimed_by_name: claimed_by ? names([claimed_by])[0] ?? null : null,
  }
}

function phoneStatus(s: State, now: Date): Family['phone_status'] {
  if (!s.family.last_seen_at) return 'never'
  const lim = s.family.demo_mode ? 60_000 : s.family.offline_minutes * 60_000
  return now.getTime() - Date.parse(s.family.last_seen_at) <= lim ? 'online' : 'offline'
}

function familyView(s: State, now: Date): Family {
  return {
    ...s.family, relatives: s.relatives, me: s.relatives.find((r) => r.id === s.me)!,
    calendar_url: '',
    phone_status: phoneStatus(s, now),
  }
}

function itemsBetween(s: State, from: Date, to: Date): ScheduleItem[] {
  const tz = s.family.tz
  const out: ScheduleItem[] = []
  for (let day = localParts(from, tz).date; day <= localParts(to, tz).date; day = addDays(day, 1)) {
    const seen = new Set<string>()
    for (const e of s.events) {
      const local = localParts(new Date(e.scheduled_at), tz).date
      if (local !== day) continue
      const t = s.tasks.find((x) => x.id === e.task_id)
      if (!t) continue
      seen.add(`${t.id}|${e.scheduled_at}`)
      out.push({ task: t, scheduled_at: e.scheduled_at, event: view(s, e) })
    }
    for (const t of s.tasks) {
      if (!occursOn(t, day)) continue
      const at = zonedToUtc(day, t.time, tz).toISOString()
      if (!seen.has(`${t.id}|${at}`)) out.push({ task: t, scheduled_at: at, event: null })
    }
  }
  return out.filter((i) => Date.parse(i.scheduled_at) >= from.getTime() && Date.parse(i.scheduled_at) < to.getTime())
    .sort((a, b) => a.scheduled_at.localeCompare(b.scheduled_at))
}

function dayBounds(s: State, now: Date, offset = 0): [Date, Date] {
  const d = addDays(localParts(now, s.family.tz).date, offset)
  return [zonedToUtc(d, '00:00', s.family.tz), zonedToUtc(addDays(d, 1), '00:00', s.family.tz)]
}

function weekStats(s: State, now: Date) {
  const tz = s.family.tz
  const today = localParts(now, tz).date
  let clean = 0
  let missed = 0
  for (let i = 6; i >= 0; i--) {
    const d = addDays(today, -i)
    const m = s.events.filter((e) => e.status === 'missed' && localParts(new Date(e.scheduled_at), tz).date === d).length
    if (m === 0) clean++
    missed += m
  }
  return { clean, missed }
}

// ---------------------------------------------------------------- приёмщик без модели

const TITLES: Record<TaskIcon, [string, string]> = {
  pill: ['Дәрі', 'Таблетка'], doctor: ['Дәрігер', 'Врач'], walk: ['Серуен', 'Прогулка'],
  food: ['Тамақ', 'Еда'], water: ['Су ішу', 'Выпить воды'], call: ['Қоңырау', 'Звонок'],
  sleep: ['Ұйқы', 'Сон'], other: ['Іс', 'Дело'],
}
const KK_PHRASE: Record<TaskIcon, (n: string, h: string) => string> = {
  pill: (n, h) => `${n}, дәрі ішетін уақыт болды.${h}`,
  doctor: (n, h) => `${n}, дәрігерге баратын уақыт.${h}`,
  walk: (n, h) => `${n}, серуендейтін уақыт.${h}`,
  food: (n, h) => `${n}, тамақтанатын уақыт.${h}`,
  water: (n, h) => `${n}, бір стақан су ішіңізші.${h}`,
  call: (n, h) => `${n}, қоңырау шалатын уақыт.${h}`,
  sleep: (n, h) => `${n}, ұйықтайтын уақыт.${h}`,
  other: (n, h) => `${n}, уақыт болды.${h}`,
}
const WEEKDAYS: [RegExp, number][] = [
  [/понедельник|дүйсенбі|pazartesi|monday/i, 1], [/вторник|сейсенбі|salı|tuesday/i, 2],
  [/сред[уа]|сәрсенбі|çarşamba|wednesday/i, 3], [/четверг|бейсенбі|perşembe|thursday/i, 4],
  [/пятниц|жұма|cuma\b|friday/i, 5], [/суббот|сенбі|cumartesi|saturday/i, 6], [/воскрес|жексенбі|pazar\b|sunday/i, 7],
]

function guessIcon(p: string): TaskIcon {
  if (/таблет|лекар|дәрі|pill|ilaç|medic|капл/i.test(p)) return 'pill'
  if (/врач|терапевт|дәрігер|doctor|doktor|больниц|емхана|поликлин/i.test(p)) return 'doctor'
  if (/вод[уы]|\bсу\b|water|\bsu\b/i.test(p)) return 'water'
  if (/прогул|серуен|walk|yürüyüş/i.test(p)) return 'walk'
  if (/обед|завтрак|ужин|\bас\b|тамақ|food|yemek|lunch|dinner/i.test(p)) return 'food'
  if (/звон|қоңырау|call|ara/i.test(p)) return 'call'
  if (/сон|спать|ұйық|sleep|uyku/i.test(p)) return 'sleep'
  return 'other'
}

function parseDraft(s: State, text: string, now: Date): Omit<Draft, 'id'> {
  const today = localParts(now, s.family.tz).date
  const parts = text.split(/[.;\n]|,\s*(?=(?:а |и |еще |ещё |в |кешке|таңертең|вечером|утром|днём|\d))/i).map((p) => p.trim()).filter(Boolean)
  const tasks: DraftTask[] = []
  let lastHintTarget: DraftTask | null = null
  for (const p of parts) {
    const icon = guessIcon(p)
    if (icon === 'other' && lastHintTarget && /короб|қорап|box|kutu|кухн|асүй|тумбоч/i.test(p)) {
      lastHintTarget.hint = p
      lastHintTarget.phrase = KK_PHRASE[lastHintTarget.icon](s.family.elder_name, ` ${cap(p)}.`)
      continue
    }
    if (icon === 'other' && !/\d/.test(p)) continue
    const uncertain: DraftTask['uncertain'] = []
    let time = ''
    const m = p.match(/(\d{1,2})[:.](\d{2})/) ?? p.match(/(?:в|at|сағат|saat)\s*(\d{1,2})(?!\d)/i) ?? p.match(/(?:^|\s)(\d{1,2})(?:\s|$|-те|-та|-де|-да)/)
    if (m) {
      const h = Number(m[1])
      if (h <= 23) time = `${String(h).padStart(2, '0')}:${m[2] ?? '00'}`
    } else if (/утр|таңертең|morning|sabah/i.test(p)) { time = '09:00'; uncertain.push('time') }
    else if (/днём|днем|күндіз|afternoon|öğle/i.test(p)) { time = '13:00'; uncertain.push('time') }
    else if (/вечер|кешке|evening|akşam/i.test(p)) { time = '19:00'; uncertain.push('time') }
    else if (/сном|ұйықтар|bed|yatmadan/i.test(p)) { time = '21:30'; uncertain.push('time') }
    else uncertain.push('time')
    let repeat: DraftTask['repeat'] = { type: 'daily' }
    const wd = WEEKDAYS.find(([re]) => re.test(p))
    if (wd && !/кажд|сайын|every|her\b/i.test(p)) {
      let d = addDays(today, 1)
      while (weekdayIso(d) !== wd[1]) d = addDays(d, 1)
      repeat = { type: 'once', date: d }
    } else if (icon === 'doctor') { repeat = { type: 'once', date: addDays(today, 1) }; uncertain.push('date') }
    const [kk, ru] = TITLES[icon]
    let title = kk
    let titleRu = ru
    if (icon === 'pill' && /давлен|қысым/i.test(p)) { title = 'Қысым дәрісі'; titleRu = 'Таблетка от давления' }
    if (icon === 'pill' && /сердц|жүрек/i.test(p)) { title = 'Жүрек дәрісі'; titleRu = 'Таблетка от сердца' }
    if (icon === 'doctor' && /терапевт/i.test(p)) { title = 'Терапевт'; titleRu = 'Врач-терапевт' }
    if (icon === 'other') uncertain.push('title')
    const dt: DraftTask = {
      type: icon === 'pill' ? 'med' : icon === 'doctor' ? 'meeting' : 'task', icon, title, title_relative: titleRu,
      hint: '', time, repeat, urgent: icon === 'pill', phrase: KK_PHRASE[icon](s.family.elder_name, ''),
      repeat_phrase: `${s.family.elder_name}, ${title.toLowerCase()} күтіп тұр.`, uncertain,
    }
    tasks.push(dt)
    lastHintTarget = dt
  }
  const unsure = tasks.find((t) => t.uncertain.includes('time'))
  return {
    status: 'pending', source_text: text, tasks,
    question: unsure ? `Во сколько напоминать: ${unsure.title_relative.toLowerCase()}?` : tasks.length ? '' : 'Что и когда нужно напоминать?',
    options: unsure ? (unsure.time >= '18:00' ? ['20:00', '21:00', '22:00'] : ['08:00', '09:00', '10:00']) : [],
    reply: 'Вот что получилось. Проверьте:', reply_lang: 'ru',
  }
}
const cap = (x: string) => x.charAt(0).toUpperCase() + x.slice(1)

// ---------------------------------------------------------------- отчёт

function buildReport(s: State, period: 'day' | 'week', lang: 'kk' | 'ru', now: Date): Report {
  const tz = s.family.tz
  const today = localParts(now, tz).date
  const from = period === 'day' ? today : addDays(today, -6)
  const evs = s.events.filter((e) => {
    const d = localParts(new Date(e.scheduled_at), tz).date
    return d >= from && d <= today && Date.parse(e.scheduled_at) <= now.getTime()
  }).sort((a, b) => a.scheduled_at.localeCompare(b.scheduled_at))
  const title = (id: number) => s.tasks.find((t) => t.id === id)?.title ?? '—'
  const hhmm = (iso: string) => localParts(new Date(iso), tz).time
  const hmm = (iso: string) => hhmm(iso).replace(/^0/, '')
  const name = (i: number) => s.relatives.find((r) => r.id === i)?.name ?? ''
  const done = evs.filter((e) => e.status === 'done' && e.confirmed_at).map((e) => ({
    task_id: e.task_id, title: title(e.task_id), scheduled: hhmm(e.scheduled_at), confirmed: hmm(e.confirmed_at!),
    by: e.confirmed_by, by_name: e.confirmed_by_name, date: localParts(new Date(e.scheduled_at), tz).date,
  }))
  const missed = evs.filter((e) => e.status === 'missed').map((e) => ({
    task_id: e.task_id, title: title(e.task_id), scheduled: hhmm(e.scheduled_at), notified: e.notified.map(name),
    date: localParts(new Date(e.scheduled_at), tz).date,
  }))
  const bars = Array.from({ length: 7 }, (_, i) => {
    const d = addDays(today, i - 6)
    const de = s.events.filter((e) => localParts(new Date(e.scheduled_at), tz).date === d)
    return { date: d, done: de.filter((e) => e.status === 'done').length, missed: de.filter((e) => e.status === 'missed').length }
  })
  // закономерности: пропуски подряд и неделя без пропусков
  const patterns: Pattern[] = []
  for (const t of s.tasks) {
    const byDay = new Map<string, MEvent[]>()
    for (const e of s.events.filter((x) => x.task_id === t.id)) {
      const d = localParts(new Date(e.scheduled_at), tz).date
      if (d >= addDays(today, -6)) byDay.set(d, [...(byDay.get(d) ?? []), e])
    }
    let streak = 0
    for (const d of [...byDay.keys()].sort().reverse()) {
      const st = new Set(byDay.get(d)!.map((e) => e.status))
      if (d === today && [...st].every((x) => x !== 'done' && x !== 'missed')) continue
      if (st.has('missed') && !st.has('done')) streak++
      else break
    }
    if (streak >= 2) patterns.push({ kind: 'missed_streak', task_id: t.id, title: t.title, count: streak, detail: '' })
    const all = [...byDay.values()].flat()
    if (byDay.size >= 7 && all.every((e) => e.status === 'done' || localParts(new Date(e.scheduled_at), tz).date === today))
      patterns.push({ kind: 'no_misses', task_id: t.id, title: t.title, count: 7, detail: '' })
  }
  patterns.push({ kind: 'offline', task_id: null, title: null, count: 45, detail: `${addDays(today, -2)} 19:10–19:55` })
  const streak = patterns.find((p) => p.kind === 'missed_streak')
  const clean = patterns.find((p) => p.kind === 'no_misses')
  const kkNum = ['', 'бір', 'екі', 'үш', 'төрт', 'бес', 'алты', 'жеті']
  const ruNum = ['', 'один', 'два', 'три', 'четыре', 'пять', 'шесть', 'семь']
  const summary = lang === 'kk'
    ? [streak && `${streak.title} ${kkNum[streak.count]} күн қатарынан өткізіп алынды.`,
      clean && `${clean.title} апта бойы үзіліссіз.`,
      'Бұрнағы күні кешке телефон 45 минут байланыста болмады.'].filter(Boolean).join(' ')
    : [streak && `«${streak.title}» пропущено ${ruNum[streak.count]} дня подряд.`,
      clean && `«${clean.title}» — без пропусков всю неделю.`,
      'Позавчера вечером телефон был не на связи 45 минут.'].filter(Boolean).join(' ')
  return {
    period, start: from, end: today, total: evs.length, done, missed, pending: evs.length - done.length - missed.length,
    bars, days_without_misses: bars.filter((b) => b.missed === 0).length, missed_week: bars.reduce((a, b) => a + b.missed, 0),
    patterns, summary,
    disclaimer: lang === 'kk' ? 'Бұл бақылау ғана, медициналық кеңес емес.' : 'Это наблюдение, а не медицинский совет.',
  }
}

// ---------------------------------------------------------------- экран пожилого

function openEvent(s: State, now: Date): MEvent | null {
  const live = s.events.filter((e) => (e.status === 'pending' || e.status === 'reminded') && start(e) <= now.getTime())
  if (live.length) return live.sort((a, b) => start(a) - start(b))[0]
  const missed = s.events.filter((e) => e.status === 'missed' && now.getTime() - Date.parse(e.scheduled_at) <= 2 * 3600_000)
  return missed.sort((a, b) => b.scheduled_at.localeCompare(a.scheduled_at))[0] ?? null
}

function checkMed(s: State, now: Date): string {
  const tz = s.family.tz
  const [a, b] = dayBounds(s, now)
  const meds = s.events.filter((e) => {
    const t = s.tasks.find((x) => x.id === e.task_id)
    return t?.type === 'med' && Date.parse(e.scheduled_at) >= a.getTime() && Date.parse(e.scheduled_at) < b.getTime()
  })
  const medTasks = s.tasks.filter((t) => t.type === 'med' && occursOn(t, localParts(now, tz).date))
  const hm = (iso: string) => localParts(new Date(iso), tz).time.replace(/^0/, '')
  if (medTasks.length <= 1) {
    const d = meds.find((e) => e.status === 'done' && e.confirmed_at)
    return d ? `Иә, дәрі ішілді · ${hm(d.confirmed_at!)}.` : 'Әзірге белгіленбеген. Күмәндансаңыз, төмендегі батырмамен қоңырау шалыңыз.'
  }
  return medTasks.map((t) => {
    const e = meds.find((x) => x.task_id === t.id)
    if (e?.status === 'done' && e.confirmed_at) return `${t.title} — ішілді · ${hm(e.confirmed_at)}`
    const at = zonedToUtc(localParts(now, tz).date, t.time, tz)
    return at > now ? `${t.title} — әлі уақыты келген жоқ · ${t.time.replace(/^0/, '')}` : `${t.title} — әзірге белгіленбеген · ${t.time.replace(/^0/, '')}`
  }).join('\n')
}

function elderTokenOk(s: State, token: string) {
  if (token !== s.family.elder_token) throw new ApiError(404, 'bad token')
}

// ---------------------------------------------------------------- API

const FAKE_JWT = 'mock.jwt.token'
const MOCK_VOICES: Voice[] = [
  { id: 'matilda', name: 'Matilda', gender: 'female' }, { id: 'lily', name: 'Lily', gender: 'female' },
  { id: 'brian', name: 'Brian', gender: 'male' }, { id: 'abyl', name: 'Abyl', gender: 'male' },
]

// за 10 и за 5 минут до дела экран говорит «через 10 минут: …»
function soonOf(s: State, n: { task_id: number; title: string; at: string } | null, now: Date) {
  if (!n) return null
  const left = (Date.parse(n.at) - now.getTime()) / 60_000
  if (left <= 0 || left > 10) return null
  const lead = left <= 5 ? 5 : 10
  const name = s.family.elder_name
  const text = ({
    kk: `${name}, ${lead} минуттан кейін: ${n.title}.`, ru: `${name}, через ${lead} минут: ${n.title}.`,
    tr: `${name}, ${lead} dakika sonra: ${n.title}.`, en: `${name}, in ${lead} minutes: ${n.title}.`,
  } as Record<string, string>)[s.family.language] ?? ''
  return { key: `${n.task_id}:${n.at}:${lead}`, task_id: n.task_id, title: n.title, at: n.at, lead, text, audio_url: null }
}

export const mockApi: Api = {
  authCode: (body) => run((s) => {
    if (body.code.trim().toUpperCase() !== s.family.code) throw new ApiError(404, 'code not found')
    if (body.relative_id !== undefined) {
      if (!s.relatives.some((r) => r.id === body.relative_id)) throw notFound()
      s.me = body.relative_id
    } else if (body.name) {
      const id = Math.max(0, ...s.relatives.map((r) => r.id)) + 1
      s.relatives.push({ id, name: body.name, relation: body.relation ?? '', telegram_linked: false,
        language: body.ui_language ?? 'ru', phone: null, email: null, notify_order: s.relatives.length + 1 })
      s.me = id
    } else {
      return { need_who: true as const, elder_name: s.family.elder_name,
        relatives: s.relatives.map(({ id, name, relation }) => ({ id, name, relation })) }
    }
    if (body.email_ticket) s.relatives.find((r) => r.id === s.me)!.email = body.email_ticket
    return { token: FAKE_JWT }
  }),
  // Демо: письмо не уходит, код всегда 123456.
  emailStart: async () => {},
  emailVerify: (email, code) => run((s) => {
    if (code !== '123456') throw new ApiError(401, 'bad code', { error: { code: 'bad_email_code' } })
    const rel = s.relatives.find((r) => r.email === email.trim().toLowerCase())
    if (rel) { s.me = rel.id; return { token: FAKE_JWT } }
    return { need_code: true as const, email_ticket: email.trim().toLowerCase() }
  }),
  authTelegram: () => run(() => ({ token: FAKE_JWT })),
  linkTelegram: (_i, code) => run((s) => {
    if (code.trim().toUpperCase() !== s.family.code) throw new ApiError(404, 'code not found')
    return { token: FAKE_JWT }
  }, false),
  createFamily: (body) => run((s) => {
    resetMock()
    const fresh = seed()
    Object.assign(s, fresh, { tasks: [], events: [], cards: [], memories: [] })
    s.family.elder_name = body.elder_name
    s.family.language = body.language
    s.family.tz = body.tz || 'Asia/Almaty'
    s.family.code = CODE
    s.family.elder_photo_url = null
    s.relatives = [{ id: 1, name: body.relative_name, relation: body.relation, telegram_linked: !!body.init_data, language: body.ui_language, phone: null, notify_order: 1 }]
    return { token: FAKE_JWT, code: s.family.code, elder_token: s.family.elder_token }
  }),

  family: () => run((s, now) => familyView(s, now), false),
  patchFamily: (body) => run((s, now) => {
    const { ui_language, phone, email, relatives: _r, me: _m, phone_status: _p, ...rest } = body
    Object.assign(s.family, rest)
    const me = s.relatives.find((r) => r.id === s.me)!
    if (ui_language) me.language = ui_language
    if (phone !== undefined) me.phone = phone || null
    if (rest.elder_email !== undefined) s.family.elder_email = rest.elder_email ? rest.elder_email.trim().toLowerCase() : null
    if (email !== undefined) {
      const norm = email ? email.trim().toLowerCase() : null
      if (norm && s.relatives.some((r) => r.id !== me.id && r.email === norm))
        throw new ApiError(409, 'email taken', { error: { code: 'email_taken' } })
      me.email = norm
    }
    return familyView(s, now)
  }),
  voices: () => run(() => MOCK_VOICES, false),
  rotateElderLink: () => run((s, now) => {
    s.family.elder_token = Math.random().toString(36).slice(2, 12)
    return familyView(s, now)
  }),
  exportFamily: () => run((s) => ({ exported_at: new Date().toISOString(), family: s.family, relatives: s.relatives, tasks: s.tasks, events: s.events, cards: s.cards }), false),
  deleteFamily: async () => { resetMock() },
  leaveFamily: () => run((s) => {
    if (s.relatives.length <= 1) throw new ApiError(409, 'last_relative', { error: { code: 'last_relative' } })
    s.relatives = s.relatives.filter((r) => r.id !== s.me).map((r, i) => ({ ...r, notify_order: i + 1 }))
    s.me = s.relatives[0].id
  }),

  logoutTelegram: async () => undefined,

  tasks: () => run((s) => s.tasks.filter((t) => t.active || true), false),
  task: (id) => run((s, now) => {
    const t = s.tasks.find((x) => x.id === id)
    if (!t) throw notFound()
    const today = localParts(now, s.family.tz).date
    const history = Array.from({ length: 7 }, (_, i) => {
      const d = addDays(today, i - 6)
      const e = s.events.find((x) => x.task_id === id && localParts(new Date(x.scheduled_at), s.family.tz).date === d)
      return { date: d, status: e?.status ?? null }
    })
    return { ...t, history }
  }, false),
  createTask: (body) => run((s) => {
    const t: Task = {
      ...body, id: nid(s), audio_url: null,
      phrase: body.phrase || `${s.family.elder_name}, ${body.title.toLowerCase()} уақыты болды.${body.hint ? ' ' + cap(body.hint) + '.' : ''}`,
      repeat_phrase: `${s.family.elder_name}, ${body.title.toLowerCase()} күтіп тұр.`,
    }
    s.tasks.push(t)
    return t
  }),
  patchTask: (id, body) => run((s) => {
    const t = s.tasks.find((x) => x.id === id)
    if (!t) throw notFound()
    const { regenerate_phrase, ...rest } = body
    Object.assign(t, rest)
    if (regenerate_phrase || ((body.title || body.hint !== undefined) && !body.phrase))
      t.phrase = `${s.family.elder_name}, ${t.title.toLowerCase()} уақыты болды.${t.hint ? ' ' + cap(t.hint) + '.' : ''}`
    return t
  }),
  deleteTask: (id) => run((s) => {
    const t = s.tasks.find((x) => x.id === id)
    if (t) t.active = false
  }),
  remindNow: (id) => run((s, now) => {
    const t = s.tasks.find((x) => x.id === id)
    if (!t) throw notFound()
    const e = newEvent(s, t, now)
    s.events.push(e)
    return view(s, e)
  }),

  createDraft: (body) => run((s, now) => {
    if (body.image_data_url && !body.text) throw new ApiError(503, 'agent unavailable')
    const d: Draft = { id: nid(s), ...parseDraft(s, body.text ?? '', now) }
    s.drafts.push(d)
    return d
  }),
  draft: (id) => run((s) => {
    const d = s.drafts.find((x) => x.id === id)
    if (!d) throw notFound()
    return d
  }, false),
  patchDraft: (id, body) => run((s) => {
    const d = s.drafts.find((x) => x.id === id)
    if (!d) throw notFound()
    if (body.tasks) d.tasks = body.tasks
    if (body.answer) {
      const unsure = d.tasks.find((t) => t.uncertain.includes('time'))
      if (unsure && /^\d{1,2}:\d{2}$/.test(body.answer)) {
        unsure.time = body.answer.padStart(5, '0')
        unsure.uncertain = unsure.uncertain.filter((u) => u !== 'time')
      }
      d.question = ''
      d.options = []
    }
    return d
  }),
  confirmDraft: (id) => run((s, now) => {
    const d = s.drafts.find((x) => x.id === id)
    if (!d) throw notFound()
    if (d.status !== 'pending') return { ...d, first_reminder: null }
    const created: Task[] = d.tasks.filter((t) => t.time).map((t) => ({
      id: nid(s), type: t.type, icon: t.icon, title: t.title, hint: t.hint, time: t.time, repeat: t.repeat,
      urgent: t.urgent, active: true, phrase: t.phrase, repeat_phrase: t.repeat_phrase, audio_url: null, photo_url: null,
    }))
    s.tasks.push(...created)
    d.status = 'accepted'
    // первое напоминание
    let first: Date | null = null
    for (const t of created) for (let i = 0; i < 8; i++) {
      const day = addDays(localParts(now, s.family.tz).date, i)
      if (!occursOn(t, day)) continue
      const at = zonedToUtc(day, t.time, s.family.tz)
      if (at > now) { if (!first || at < first) first = at; break }
    }
    return { ...d, first_reminder: first ? first.toISOString() : null }
  }),
  rejectDraft: (id) => run((s) => {
    const d = s.drafts.find((x) => x.id === id)
    if (!d) throw notFound()
    d.status = 'rejected'
    return d
  }),
  previewPhrase: () => run(() => ({ audio_url: null }), false),

  today: () => run((s, now): Today => {
    const [a, b] = dayBounds(s, now)
    const items = itemsBetween(s, a, b)
    const missed = s.events.filter((e) => e.status === 'missed' && !e.claimed_by && now.getTime() - Date.parse(e.scheduled_at) < 24 * 3600_000)
      .sort((x, y) => y.scheduled_at.localeCompare(x.scheduled_at)).slice(0, 1).map((e) => view(s, e))
    const next = items.find((i) => Date.parse(i.scheduled_at) > now.getTime() && (!i.event || i.event.status === 'pending')) ?? null
    const w = weekStats(s, now)
    return { items, missed, next, days_without_misses: w.clean, missed_week: w.missed }
  }),
  schedule: (from, to) => run((s) => itemsBetween(s, new Date(from), new Date(to)), false),
  patchEvent: (id, action) => run((s, now) => {
    const e = s.events.find((x) => x.id === id)
    if (!e) throw notFound()
    if (action === 'done') { e.status = 'done'; e.confirmed_at = now.toISOString(); e.confirmed_by = 'relative'; e.confirmed_by_name = s.relatives.find((r) => r.id === s.me)!.name; e.claimed_by = s.me }
    if (action === 'ill_call') e.claimed_by = s.me
    if (action === 'snooze') { e.status = 'snoozed'; e.snoozed_until = new Date(now.getTime() + (s.family.demo_mode ? 60_000 : 15 * 60_000)).toISOString(); e.claimed_by = s.me }
    return view(s, e)
  }),

  report: (period, lang) => run((s, now) => buildReport(s, period, lang, now), false),
  sendReport: () => run(() => undefined, false),

  cards: () => run((s) => s.cards, false),
  createCard: (body) => run((s) => {
    const c: Card = { id: nid(s), name: body.name, relation: body.relation, phrase: body.phrase, photo_url: body.photo_url ?? null, audio_url: null, voice_recorded: false }
    s.cards.push(c)
    return c
  }),
  patchCard: (id, body) => run((s) => {
    const c = s.cards.find((x) => x.id === id)
    if (!c) throw notFound()
    Object.assign(c, body)
    return c
  }),
  deleteCard: (id) => run((s) => { s.cards = s.cards.filter((c) => c.id !== id) }),
  memories: () => run((s) => s.memories ?? [], false),
  geo: () => run((s) => s.geo ?? mockGeo(), false),
  patchGeo: (body) => run((s) => {
    const g = (s.geo ??= mockGeo())
    if (body.enabled !== undefined) g.enabled = body.enabled
    if (body.radius) { g.home = g.home ? { ...g.home, radius: body.radius } : null }
    if (body.home_lat !== undefined && body.home_lng !== undefined) g.home = { lat: body.home_lat, lng: body.home_lng, radius: g.home?.radius ?? 300 }
    if (body.clear_home) g.home = null
    if (body.home_address !== undefined) g.home_address = body.home_address.trim()
    return g
  }),
  elderLocation: (token, body) => run((s) => {
    elderTokenOk(s, token)
    const g = (s.geo ??= mockGeo())
    if (!g.enabled) return { enabled: false }
    g.track.push({ ...body, at: new Date().toISOString() })
    g.last = g.track[g.track.length - 1]
    return { enabled: true }
  }),
  elderMemories: (token) => run((s) => { elderTokenOk(s, token); return s.memories ?? [] }, false),
  createMemory: (body) => run((s) => {
    if (!body.photo_url && !body.text?.trim() && !body.title?.trim()) throw new ApiError(422, 'empty')
    const me = s.relatives.find((r) => r.id === s.me)
    const x: Memory = { id: nid(s), album: body.album ?? '', title: body.title ?? '', text: body.text ?? '', year: body.year ?? null,
      photo_url: body.photo_url ?? null, audio_url: null, author: me?.name ?? null, relative_id: s.me, created_at: new Date().toISOString() }
    ;(s.memories ??= []).push(x)
    return x
  }),
  patchMemory: (id, body) => run((s) => {
    const x = (s.memories ?? []).find((m) => m.id === id)
    if (!x) throw notFound()
    Object.assign(x, Object.fromEntries(Object.entries(body).filter(([, v]) => v !== undefined)))
    return x
  }),
  deleteMemory: (id) => run((s) => { s.memories = (s.memories ?? []).filter((m) => m.id !== id) }),
  cardVoice: async (id, audio) => {
    const url = await blobToDataUrl(audio)
    return run((s) => {
      const c = s.cards.find((x) => x.id === id)
      if (!c) throw notFound()
      c.audio_url = url
      c.voice_recorded = true
      return c
    })
  },
  suggestCardPhrase: (body) => run((s) => {
    const rel: Record<string, string> = { daughter: 'қызыңыз', son: 'ұлыңыз', granddaughter: 'немереңіз', grandson: 'немереңіз', husband: 'күйеуіңіз', wife: 'әйеліңіз', sister: 'әпкеңіз', brother: 'ағаңыз', neighbor: 'көршіңіз', friend: 'құрбыңыз', doctor: 'дәрігеріңіз' }
    const r = rel[body.relation]
    const first = s.family.language === 'kk' && r ? `${body.name}, сіздің ${r}.` : `${body.name}.`
    return { phrase: body.about ? `${first} ${cap(body.about.trim()).replace(/\.?$/, '.')}` : first }
  }, false),
  uploadPhoto: async (file) => ({ url: await blobToDataUrl(file) }),

  elderPoll: (token) => run((s, now) => {
    elderTokenOk(s, token)
    s.family.last_seen_at = now.toISOString()
    const tz = s.family.tz
    const e = openEvent(s, now)
    let event: ElderEvent | null = null
    if (e) {
      const t = s.tasks.find((x) => x.id === e.task_id)!
      let play = false
      if (e.status === 'pending') { e.status = 'reminded'; e.reminded_count = 1; play = true }
      if (e.play_pending) { play = true; e.play_pending = false }
      event = {
        id: e.id, task_id: t.id, type: t.type, icon: t.icon, title: t.title, hint: t.hint, photo_url: t.photo_url,
        phrase: e.reminded_count > 1 ? t.repeat_phrase : t.phrase, audio_url: t.audio_url, scheduled_at: e.scheduled_at,
        status: e.status, play, repeat: e.reminded_count > 1, can_snooze: e.snooze_count < 2 && e.status !== 'missed',
      }
    }
    const [a, b] = dayBounds(s, now)
    const items = itemsBetween(s, a, b)
    const nxt = items.find((i) => Date.parse(i.scheduled_at) > now.getTime() && !i.event)
    const hm = (iso: string) => localParts(new Date(iso), tz).time.replace(/^0/, '')
    const call = [...s.relatives].sort((x, y) => x.notify_order - y.notify_order)[0]
    return {
      elder_name: s.family.elder_name, language: s.family.language, tz, now: now.toISOString(), event,
      next: nxt ? { time: localParts(new Date(nxt.scheduled_at), tz).time, title: nxt.task.title } : null,
      done_today: items.filter((i) => i.event?.status === 'done' && i.event.confirmed_at).map((i) => ({ title: i.task.title, time: hm(i.event!.confirmed_at!) })),
      snoozed: items.filter((i) => i.event?.status === 'snoozed').map((i) => ({ title: i.task.title, until: hm(i.event!.snoozed_until!) })),
      has_meds: items.some((i) => i.task.type === 'med'),
      call: call?.phone ? { name: call.name, phone: call.phone } : null,
      geo: (s.geo ?? mockGeo()).enabled,
      outside: (s.geo ?? mockGeo()).inside === false,
      soon: soonOf(s, nxt ? { task_id: nxt.task.id, title: nxt.task.title, at: nxt.scheduled_at } : null, now),
    }
  }),
  elderAck: (token, id) => run((s, now) => {
    elderTokenOk(s, token)
    const e = s.events.find((x) => x.id === id)
    if (!e) throw notFound()
    e.status = 'done'
    e.confirmed_at = now.toISOString()
    e.confirmed_by = 'button'
    return { time: localParts(now, s.family.tz).time.replace(/^0/, '') }
  }),
  elderSnooze: (token, id) => run((s, now) => {
    elderTokenOk(s, token)
    const e = s.events.find((x) => x.id === id)
    if (!e) throw notFound()
    if (e.snooze_count >= 2) throw new ApiError(409, 'no more snoozes')
    const ms = s.family.demo_mode ? 60_000 : 15 * 60_000
    e.status = 'snoozed'
    e.snooze_count++
    e.snoozed_until = new Date(now.getTime() + ms).toISOString()
    return { until: e.snoozed_until, minutes: Math.round(ms / 60000) }
  }),
  elderVoice: (token) => run((s) => {
    elderTokenOk(s, token)
    // Без сервера распознавания нет: честно просим нажать кнопку.
    return { heard: null, intent: 'unclear', screen: 'reminder', answer: 'Түсіне алмадым. Орындасаңыз, «Дайын» батырмасын басыңыз.', answer_audio_url: null }
  }, false),
  elderCheck: (token) => run((s, now) => {
    elderTokenOk(s, token)
    return { text: checkMed(s, now), audio_url: null }
  }, false),
  myCard: () => run((s) => {
    const me = s.relatives.find((r) => r.id === s.me)
    if (!me) throw notFound()
    let c = s.cards.find((x) => x.relative_id === me.id)
      ?? s.cards.find((x) => !x.relative_id && x.name.split(' ')[0].toLowerCase() === me.name.split(' ')[0].toLowerCase())
    if (c) { c.relative_id = me.id; return c }
    c = { id: Math.max(0, ...s.cards.map((x) => x.id)) + 1, name: me.name, relation: me.relation, phrase: `${me.name}, сіздің ${me.relation === 'daughter' ? 'қызыңыз' : 'туысыңыз'}.`,
      photo_url: null, audio_url: null, voice_recorded: false, video_url: null, relative_id: me.id }
    s.cards.push(c)
    return c
  }),
  cardVideo: async (id, video) => {
    const url = await blobToDataUrl(video)
    return run((s) => {
      const c = s.cards.find((x) => x.id === id)
      if (!c) throw notFound()
      c.video_url = url
      return c
    })
  },
  deleteCardVideo: (id) => run((s) => {
    const c = s.cards.find((x) => x.id === id)
    if (!c) throw notFound()
    c.video_url = null
    return c
  }),
  elderCards: (token) => run((s) => { elderTokenOk(s, token); return s.cards }, false),
  elderCompanion: (token, mode, input) => run((s, now) => {
    elderTokenOk(s, token)
    const name = s.family.elder_name
    const kk = s.family.language !== 'ru'
    const said = (input.text ?? (input.audio ? (kk ? 'Бүгін қандай күн?' : 'Какой сегодня день?') : '')).trim()
    const low = said.toLowerCase()
    const mem = (s.memories ?? []).find((m) => m.id === input.memoryId) ?? (s.memories ?? [])[0] ?? null
    const call = [...s.relatives].sort((a, b) => a.notify_order - b.notify_order)[0]?.name ?? ''
    let answer: string
    let known = true
    let topic = 'other'
    const lost = /адас|қайдамын|где я|заблудил/.test(low)
    const distress = lost || /қорқ|жалғыз|страшно|боюсь/.test(low)
    if (mode === 'talk' && !lost) {
      topic = 'memory'
      answer = mem
        ? (said ? (kk ? `${name}, қандай жақсы. Ол кезде сізге не ұнайтын еді?` : `${name}, как хорошо. Что вам тогда больше всего нравилось?`)
          : (kk ? `${name}, ${mem.title || mem.album} туралы әңгімелесейік. Ол кезде қандай едіңіз?` : `${name}, давайте вспомним: ${mem.title || mem.album}. Каким было то время?`))
        : (kk ? `${name}, альбом әзірге бос. ${call} суреттер қосады.` : `${name}, альбом пока пуст. ${call} добавит фотографии.`)
    } else if (lost) {
      topic = 'place'
      answer = kk ? `${name}, қорықпаңыз, отбасыңызға хабар бердім. Төмендегі «Мен адасып қалдым» батырмасын басыңыз — жаныңыздағы адам үйге жол табуға көмектеседі.`
        : `${name}, не бойтесь, я уже сообщил вашим родным. Нажмите большую кнопку «Не знаю, где я» ниже — человек рядом поможет найти дорогу домой.`
    } else if (distress) {
      answer = kk ? `${name}, бәрі жақсы, мен осындамын. Отбасыңызға хабар берейін.` : `${name}, всё хорошо, я рядом. Я сообщу вашим родным.`
    } else if (/күн|день|число/.test(low)) {
      topic = 'day'
      const lp = localParts(now, s.family.tz)
      const [, mo, dd] = lp.date.split('-').map(Number)
      const dict = kk ? kkDict : ruDict
      answer = `${name}, ${kk ? 'бүгін' : 'сегодня'} ${dict.weekday[String(weekdayIso(lp.date)) as '1'].toLowerCase()}, ${dd} ${dict.month[String(mo) as '1']}.`
    } else if (/сағат|час|время/.test(low)) {
      topic = 'time'
      answer = `${name}, ${kk ? 'қазір' : 'сейчас'} ${localParts(now, s.family.tz).time}.`
    } else if (/дәрі|таблет/.test(low)) {
      topic = 'medicine'
      answer = kk ? `${name}, таңертеңгі дәріні 9:05-те іштіңіз. Кешкісі сағат 21:00-де.` : `${name}, утреннюю таблетку вы приняли в 9:05. Вечерняя — в 21:00.`
    } else {
      known = false
      answer = kk ? `${name}, мен мұны білмеймін. ${call} қоңырау шалайық.` : `${name}, этого я не знаю. Давайте позвоним: ${call}.`
    }
    ;(s.talks ??= []).unshift({ at: now.toISOString(), mode, said, answer, topic, known, distress })
    return { heard: input.audio ? said : null, answer, audio_url: null, known, topic, distress, lost,
      memory: mode === 'talk' && mem ? { id: mem.id, title: mem.title || mem.album, year: mem.year, photo_url: mem.photo_url } : null }
  }),
  talks: () => run((s) => s.talks ?? [], false),
  insights: (lang) => run((s) => {
    const kk = lang === 'kk'
    const qs = (s.talks ?? []).filter((t) => t.mode === 'ask')
    const counts = new Map<string, number>()
    for (const q of qs) counts.set(q.said, (counts.get(q.said) ?? 0) + 1)
    const today = new Date()
    const iso = (d: number) => new Date(today.getTime() - d * 86_400_000).toISOString().slice(0, 10)
    return {
      start: iso(29), end: iso(0),
      tasks: [
        { title: kk ? 'Таңғы дәрі' : 'Утренняя таблетка', total: 30, done: 30, late: 1, missed: 0, rate: 100 },
        { title: kk ? 'Кешкі дәрі' : 'Вечерняя таблетка', total: 30, done: 25, late: 3, missed: 5, rate: 83 },
        { title: kk ? 'Серуен' : 'Прогулка', total: 12, done: 11, late: 0, missed: 1, rate: 92 },
      ],
      total: 72, done: 66, late: 4, missed: 6, by_relative: 2,
      weeks: [3, 2, 1, 0].map((w) => ({ start: iso(7 * w + 6), total: 18, done: w ? 17 : 14, missed: w ? 1 : 4, late: w ? 0 : 2, delay_min: w ? 4 : 11, questions: w ? 6 : 19, distress: w ? 0 : 1, outside: w ? 0 : 2 })),
      signals: kk ? [
        { kind: 'missed_up', text: 'Өткізіп алу көбейді: апталық еске салулардың 6% → 22%.', before: 6, now: 22 },
        { kind: 'slower', text: 'Еске салуға баяу жауап береді: әдетте 4 мин, осы аптада 11 мин.', before: 4, now: 11 },
        { kind: 'repeat_question', text: '«Айгүл қашан келеді?» сұрағын қайталайды — аптасына 9 рет.', before: null, now: 9 },
      ] : [
        { kind: 'missed_up', text: 'Пропусков стало больше: 6% → 22% напоминаний за неделю.', before: 6, now: 22 },
        { kind: 'slower', text: 'Отвечает на напоминания медленнее: обычно через 4 мин, на этой неделе через 11 мин.', before: 4, now: 11 },
        { kind: 'repeat_question', text: 'Повторяет вопрос «Когда придёт Айгүл?» — 9 раз за неделю.', before: null, now: 9 },
      ],
      frequent: [...counts].map(([text, count]) => ({ text, count })).sort((a, b) => b.count - a.count).slice(0, 5),
      summary: kk ? 'Таңғы дәрі 30 күн бойы үзіліссіз ішілді. Кешкі дәрі 30-дың 5-інде өткізіліп алынды, оның 4-еуі соңғы аптада. Соңғы аптада еске салуға жауап беру 4 минуттан 11 минутқа баяулады, бір сұрақ жиі қайталанады.'
        : 'Утренняя таблетка принималась без пропусков 30 дней. Вечерняя пропущена 5 раз из 30, из них 4 — на последней неделе. За последнюю неделю ответ на напоминания замедлился с 4 до 11 минут, чаще повторяется один и тот же вопрос.',
      questions: kk ? ['Кешкі дәріні басқа уақытқа ауыстыруға бола ма?', 'Еске салуға баяу жауап беруі қалыпты ма?', 'Қайталанатын сұрақтарға үйде қалай жауап берген дұрыс?']
        : ['Можно ли перенести вечерний приём на другое время?', 'Нормально ли, что реакция на напоминания замедлилась?', 'Как лучше отвечать дома на повторяющиеся вопросы?'],
      disclaimer: kk ? 'Бұл отбасы мен қосымшаның бақылауы, медициналық қорытынды емес. Қорытындыны дәрігер жасайды.' : 'Это наблюдения семьи и приложения, а не медицинское заключение. Выводы делает врач.',
      ai: true,
    }
  }, false),
  elderLost: (token) => run((s) => {
    elderTokenOk(s, token)
    const g = (s.geo ??= mockGeo())
    const calls = [...s.relatives].sort((a, b) => a.notify_order - b.notify_order).filter((r) => r.phone)
      .slice(0, 3).map((r) => ({ name: r.name, relation: r.relation, phone: r.phone ?? '' }))
    return { notified: s.relatives.filter((r) => r.telegram_linked || r.email).length, elder_name: s.family.elder_name,
      home_address: g.home_address ?? 'Алматы, Абай даңғылы 10, 5-пәтер', home: g.home, calls }
  }, false),
  elderSos: (token) => run((s) => { elderTokenOk(s, token); return { notified: s.relatives.filter((r) => r.telegram_linked || r.email).length } }, false),
}

function blobToDataUrl(b: Blob): Promise<string> {
  return new Promise((res, rej) => {
    const r = new FileReader()
    r.onload = () => res(String(r.result))
    r.onerror = rej
    r.readAsDataURL(b)
  })
}

export const MOCK_ELDER_TOKEN = TOKEN
export const MOCK_CODE = CODE
// для отладки
export const _dateKey = dateKey
