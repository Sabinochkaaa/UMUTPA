import { createI18n } from 'vue-i18n'
import kk from './kk.json'
import ru from './ru.json'
import type { UiLang } from '../api/types'

// Словари собираются из backend/scripts/build_i18n.py — правьте там, не здесь.
const saved = localStorage.getItem('umutpa.lang') as UiLang | null

export const i18n = createI18n({
  legacy: false,
  locale: saved ?? 'kk',
  fallbackLocale: 'ru',
  messages: { kk, ru },
})

export function setUiLang(lang: UiLang) {
  i18n.global.locale.value = lang
  localStorage.setItem('umutpa.lang', lang)
  document.documentElement.lang = lang
}
