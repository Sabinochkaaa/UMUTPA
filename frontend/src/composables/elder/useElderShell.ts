// Экран пожилого всегда светлый и на языке семьи (ТЗ, «Цвета», «Типографика»).
// Пока страница открыта: убираем класс dark (мог остаться от кабинета), тёплый фон
// у <html> (виден при оттягивании), theme-color и lang. При уходе возвращаем как было.
import { onBeforeUnmount, onMounted, watch } from 'vue'
import { useElder } from './useElder'

const ELDER_BG = '#FBF8F2'

export function useElderShell() {
  const { lang } = useElder()
  const html = document.documentElement
  const meta = document.querySelector('meta[name=theme-color]')
  const prev = { dark: false, lang: '', bg: '', theme: '' }

  onMounted(() => {
    prev.dark = html.classList.contains('dark')
    prev.lang = html.lang
    prev.bg = html.style.background
    prev.theme = meta?.getAttribute('content') ?? ''
    html.classList.remove('dark')
    html.style.background = ELDER_BG
    meta?.setAttribute('content', ELDER_BG)
  })
  const stop = watch(lang, (l) => { html.lang = l }, { immediate: true })
  onBeforeUnmount(() => {
    stop()
    if (prev.dark) html.classList.add('dark')
    html.lang = prev.lang
    html.style.background = prev.bg
    if (prev.theme) meta?.setAttribute('content', prev.theme)
  })
}
