import { createI18n } from 'vue-i18n'
import kk from './kk.json'
import ru from './ru.json'
import tr from './tr.json'
import en from './en.json'
import type { UiLang } from '../api/types'

// Словари собираются из backend/scripts/build_i18n.py — правьте там, не здесь.
/** Язык сайта: казахский, русский, английский, турецкий. */
export type SiteLang = 'kk' | 'ru' | 'en' | 'tr'
export const SITE_LANGS: { v: SiteLang; short: string; name: string }[] = [
  { v: 'kk', short: 'Қаз', name: 'Қазақша' },
  { v: 'ru', short: 'Рус', name: 'Русский' },
  { v: 'en', short: 'Eng', name: 'English' },
  { v: 'tr', short: 'Tür', name: 'Türkçe' },
]
const isSiteLang = (v: unknown): v is SiteLang => v === 'kk' || v === 'ru' || v === 'en' || v === 'tr'

function initial(): SiteLang {
  const saved = localStorage.getItem('umutpa.lang')
  if (isSiteLang(saved)) return saved
  const nav = (navigator.language || '').slice(0, 2).toLowerCase()
  return isSiteLang(nav) ? nav : 'kk'
}

export const i18n = createI18n({
  legacy: false,
  locale: initial(),
  fallbackLocale: { tr: ['en', 'ru'], en: ['ru'], default: ['ru'] },
  missingWarn: false,
  fallbackWarn: false,
  messages: { kk, ru, tr, en },
})

export function setUiLang(lang: SiteLang) {
  i18n.global.locale.value = lang
  localStorage.setItem('umutpa.lang', lang)
  document.documentElement.lang = lang
}

/** Язык для сервера (оповещения бота): казахский или русский; английский и турецкий — русский. */
export const serverLang = (lang: string = i18n.global.locale.value): UiLang => (lang === 'kk' ? 'kk' : 'ru')

/** Язык из профиля на сервере применяем, только если на этом устройстве не выбран английский или турецкий. */
export function applyServerLang(lang: UiLang) {
  const saved = localStorage.getItem('umutpa.lang')
  if (saved === 'en' || saved === 'tr') return
  setUiLang(lang)
}
