// Даты и подписи по словарям (Intl для kk на телефонах бывает неверным — ТЗ, раздел 8).
import { useI18n } from 'vue-i18n'
import { localParts, partOfDay, shortTime, minutesAgo } from '../lib/time'
import type { EventStatus, Repeat, TaskType } from '../api/types'

export function useFormat() {
  const { t } = useI18n()

  const weekday = (n: number) => t(`weekday.${n}`)
  const weekdayShort = (n: number) => t(`weekday_short.${n}`)
  const month = (n: number) => t(`month.${n}`)

  /** «Сенбі, 5 желтоқсан» (+ « · Күндіз»). */
  function dateLine(d: Date, tz: string, withPart = false) {
    const p = localParts(d, tz)
    const [, m, day] = p.date.split('-').map(Number)
    let s = `${weekday(p.weekday)}, ${day} ${month(m)}`
    if (withPart) s += ` · ${t(`part.${partOfDay(p.hour)}`)}`
    return s
  }

  function dateShort(iso: string) {
    const [, m, d] = iso.split('-').map(Number)
    return `${d} ${month(m)}`
  }

  function greeting(d: Date, tz: string) {
    const part = partOfDay(localParts(d, tz).hour)
    return t(`greet.${part === 'night' ? 'evening' : part}`)
  }

  const hhmm = (iso: string, tz: string) => localParts(new Date(iso), tz).time
  const hmm = (iso: string, tz: string) => shortTime(localParts(new Date(iso), tz).time)

  function ago(iso: string) {
    const n = minutesAgo(iso)
    return n < 1 ? t('ago.now') : t('ago.min', { n })
  }

  function repeatLabel(r: Repeat) {
    if (r.type === 'daily') return t('repeat.daily')
    if (r.type === 'weekly') {
      const days = [...r.days].sort()
      if (days.join() === '1,2,3,4,5') return t('repeat.weekdays')
      if (days.length === 7) return t('repeat.daily')
      return days.map(weekdayShort).join(', ')
    }
    const [y, m, d] = r.date.split('-').map(Number)
    const wd = ((new Date(Date.UTC(y, m - 1, d)).getUTCDay() + 6) % 7) + 1
    return `${weekdayShort(wd)}, ${d} ${month(m)}`
  }

  const statusLabel = (s: EventStatus) => t(`status.${s}`)
  const typeLabel = (x: TaskType) => t(`type.${x}`)

  return { dateLine, dateShort, greeting, hhmm, hmm, ago, repeatLabel, statusLabel, typeLabel, weekday, weekdayShort, month }
}
