// Время: события хранятся в UTC, показываются и планируются в поясе семьи (IANA).

export interface LocalParts { date: string; time: string; hour: number; minute: number; weekday: number }

const fmtCache = new Map<string, Intl.DateTimeFormat>()
function fmt(tz: string) {
  let f = fmtCache.get(tz)
  if (!f) {
    f = new Intl.DateTimeFormat('en-CA', {
      timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit',
      hour: '2-digit', minute: '2-digit', hourCycle: 'h23', weekday: 'short',
    })
    fmtCache.set(tz, f)
  }
  return f
}
const WD: Record<string, number> = { Mon: 1, Tue: 2, Wed: 3, Thu: 4, Fri: 5, Sat: 6, Sun: 7 }

/** Дата и время в поясе tz: { date: 'YYYY-MM-DD', time: 'HH:MM', weekday: 1..7 } */
export function localParts(d: Date, tz: string): LocalParts {
  const p = Object.fromEntries(fmt(tz).formatToParts(d).map((x) => [x.type, x.value]))
  const hour = Number(p.hour)
  return { date: `${p.year}-${p.month}-${p.day}`, time: `${p.hour}:${p.minute}`, hour, minute: Number(p.minute), weekday: WD[p.weekday] }
}

/** 'YYYY-MM-DD' + 'HH:MM' в поясе tz → Date (UTC). */
export function zonedToUtc(date: string, time: string, tz: string): Date {
  const [y, mo, d] = date.split('-').map(Number)
  const [h, mi] = time.split(':').map(Number)
  const asUtc = Date.UTC(y, mo - 1, d, h, mi)
  const lp = localParts(new Date(asUtc), tz)
  const [ly, lm, ld] = lp.date.split('-').map(Number)
  const offset = Date.UTC(ly, lm - 1, ld, lp.hour, lp.minute) - asUtc
  return new Date(asUtc - offset)
}

export function addDays(date: string, n: number): string {
  const [y, m, d] = date.split('-').map(Number)
  const t = new Date(Date.UTC(y, m - 1, d + n))
  return t.toISOString().slice(0, 10)
}

/** 1 = понедельник … 7 = воскресенье */
export function weekdayIso(date: string): number {
  const [y, m, d] = date.split('-').map(Number)
  return ((new Date(Date.UTC(y, m - 1, d)).getUTCDay() + 6) % 7) + 1
}

export const dateKey = (d: Date, tz: string) => localParts(d, tz).date

/** Часть дня: утро с 05:00, день с 12:00, вечер с 18:00, ночь с 23:00. */
export function partOfDay(hour: number): 'morning' | 'day' | 'evening' | 'night' {
  if (hour >= 5 && hour < 12) return 'morning'
  if (hour >= 12 && hour < 18) return 'day'
  if (hour >= 18 && hour < 23) return 'evening'
  return 'night'
}

/** 9:05 — для фраз и отметок; 09:00 — для списков. */
export const shortTime = (hhmm: string) => hhmm.replace(/^0(\d)/, '$1')

export function minutesAgo(iso: string, now = new Date()): number {
  return Math.max(0, Math.floor((now.getTime() - Date.parse(iso)) / 60000))
}
