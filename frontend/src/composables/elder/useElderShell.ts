// Экран пожилого на языке семьи и с тёплым фоном (ТЗ, «Цвета», «Типографика»).
// Пока страница открыта: тёплый фон у <html> (виден при оттягивании), theme-color и lang.
// При уходе возвращаем как было.
import { onBeforeUnmount, onMounted, watch } from 'vue'
import { useElder } from './useElder'

const ELDER_BG = '#FBF8F2'

export function useElderShell() {
  const { lang } = useElder()
  const html = document.documentElement
  const meta = document.querySelector('meta[name=theme-color]')
  const prev = { lang: '', bg: '', theme: '' }

  onMounted(() => {
    prev.lang = html.lang
    prev.bg = html.style.background
    prev.theme = meta?.getAttribute('content') ?? ''
    html.style.background = ELDER_BG
    meta?.setAttribute('content', ELDER_BG)
  })
  const stop = watch(lang, (l) => { html.lang = l }, { immediate: true })
  onBeforeUnmount(() => {
    stop()
    html.lang = prev.lang
    html.style.background = prev.bg
    if (prev.theme) meta?.setAttribute('content', prev.theme)
  })
}
