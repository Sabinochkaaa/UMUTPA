import { describe, expect, it } from 'vitest'
import { addDays, localParts, partOfDay, shortTime, weekdayIso, zonedToUtc } from '../lib/time'

describe('time', () => {
  it('переводит местное время семьи в UTC и обратно', () => {
    const d = zonedToUtc('2026-12-05', '09:00', 'Asia/Almaty')
    expect(localParts(d, 'Asia/Almaty').time).toBe('09:00')
    expect(localParts(d, 'Asia/Almaty').date).toBe('2026-12-05')
    expect(zonedToUtc('2026-07-01', '12:00', 'Europe/Istanbul').toISOString()).toBe('2026-07-01T09:00:00.000Z')
  })
  it('переходит через месяц и год', () => {
    expect(addDays('2026-12-31', 1)).toBe('2027-01-01')
    expect(addDays('2026-03-01', -1)).toBe('2026-02-28')
  })
  it('понедельник = 1, воскресенье = 7', () => {
    expect(weekdayIso('2026-12-07')).toBe(1)
    expect(weekdayIso('2026-12-06')).toBe(7)
  })
  it('части дня и короткое время', () => {
    expect([partOfDay(4), partOfDay(5), partOfDay(12), partOfDay(18), partOfDay(23)]).toEqual(['night', 'morning', 'day', 'evening', 'night'])
    expect(shortTime('09:05')).toBe('9:05')
    expect(shortTime('19:00')).toBe('19:00')
  })
})
