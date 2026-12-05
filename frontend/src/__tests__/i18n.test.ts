import { describe, expect, it } from 'vitest'
import kk from '../i18n/kk.json'
import ru from '../i18n/ru.json'
import tr from '../i18n/tr.json'
import en from '../i18n/en.json'

type Dict = { [k: string]: string | Dict }
function keys(d: Dict, prefix = ''): string[] {
  return Object.entries(d).flatMap(([k, v]) => (typeof v === 'string' ? [prefix + k] : keys(v, `${prefix}${k}.`)))
}
function placeholders(d: Dict): Map<string, string> {
  const out = new Map<string, string>()
  const walk = (x: Dict, p: string) => Object.entries(x).forEach(([k, v]) => {
    if (typeof v === 'string') out.set(p + k, [...v.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort().join(','))
    else walk(v, `${p}${k}.`)
  })
  walk(d, '')
  return out
}

describe('словари', () => {
  const kkKeys = keys(kk as Dict)
  const ruKeys = keys(ru as Dict)
  it('казахский и русский совпадают по ключам', () => {
    expect(kkKeys.filter((k) => !ruKeys.includes(k))).toEqual([])
    expect(ruKeys.filter((k) => !kkKeys.includes(k))).toEqual([])
  })
  it('подстановки {name} одинаковые в kk и ru', () => {
    const a = placeholders(kk as Dict)
    const b = placeholders(ru as Dict)
    expect([...a].filter(([k, v]) => b.get(k) !== v).map(([k]) => k)).toEqual([])
  })
  it('турецкий и английский покрывают одни и те же ключи экрана близкого', () => {
    const t = keys(tr as Dict)
    const e = keys(en as Dict)
    expect(t.length).toBeGreaterThan(40)
    expect(t.filter((k) => !e.includes(k))).toEqual([])
    expect(t.filter((k) => !kkKeys.includes(k))).toEqual([])
  })
  it('английский и турецкий переводят весь сайт, подстановки как в русском', () => {
    const b = placeholders(ru as Dict)
    for (const d of [en as Dict, tr as Dict]) {
      const k = keys(d)
      expect(ruKeys.filter((x) => !k.includes(x))).toEqual([])
      const p = placeholders(d)
      expect([...b].filter(([x, v]) => p.get(x) !== v).map(([x]) => x)).toEqual([])
    }
  })
  it('в значениях нет символов, ломающих vue-i18n', () => {
    const bad = (d: Dict) => keys(d).filter((k) => {
      const v = k.split('.').reduce<string | Dict>((x, p) => (x as Dict)[p], d) as string
      return /[@|]/.test(v)
    })
    expect([...bad(kk as Dict), ...bad(ru as Dict), ...bad(tr as Dict), ...bad(en as Dict)]).toEqual([])
  })
})
