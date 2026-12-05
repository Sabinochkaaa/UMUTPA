<script setup lang="ts">
// «Қаз · Рус»: переключатель языка интерфейса. persist=false — только на этой странице (лендинг).
import { useI18n } from 'vue-i18n'
import { setUiLang } from '../../i18n'
import { haptic } from '../../composables/useTelegram'
import type { UiLang } from '../../api/types'

const { locale } = useI18n({ useScope: 'global' })
const langs: { v: UiLang; label: string; name: string }[] = [
  { v: 'kk', label: 'Қаз', name: 'Қазақша' },
  { v: 'ru', label: 'Рус', name: 'Русский' },
]
function pick(v: UiLang) {
  haptic.select()
  setUiLang(v)
}
</script>

<template>
  <div class="inline-flex items-center rounded-full bg-surface-2 p-1" role="group" aria-label="Тіл · Язык">
    <button
      v-for="l in langs" :key="l.v" type="button" :lang="l.v" :aria-label="l.name" :aria-pressed="locale === l.v"
      class="press h-10 min-w-12 rounded-full px-3 text-small font-semibold"
      :class="locale === l.v ? 'bg-primary text-on-primary' : 'text-ink'"
      @click="pick(l.v)"
    >{{ l.label }}</button>
  </div>
</template>
