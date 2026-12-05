import { createI18n } from 'vue-i18n'
import kk from './kk.json'
import ru from './ru.json'
import tr from './tr.json'
import en from './en.json'
import type { UiLang } from '../api/types'

// Словари собираются из backend/scripts/build_i18n.py — правьте там, не здесь.
const saved = localStorage.getItem('umutpa.lang') as UiLang | null

export const i18n = createI18n({
  legacy: false,
  locale: saved ?? 'kk',
  fallbackLocale: 'ru',
  // tr и en — только экран близкого; кабинет родных на казахском и русском
  messages: { kk, ru, tr, en },
})

export function setUiLang(lang: UiLang) {
  i18n.global.locale.value = lang
  localStorage.setItem('umutpa.lang', lang)
  document.documentElement.lang = lang
}
