<script setup lang="ts">
// Переключатель языка сайта: Қаз · Рус · Eng · Tür. compact — кнопка с выпадающим списком (шапки кабинетов).
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { Check, Globe } from 'lucide-vue-next'
import { SITE_LANGS, setUiLang, type SiteLang } from '../../i18n'
import { haptic } from '../../composables/useTelegram'

defineProps<{ compact?: boolean }>()
const { locale } = useI18n({ useScope: 'global' })
const open = ref(false)
const root = ref<HTMLElement | null>(null)
function pick(v: SiteLang) {
  haptic.select()
  setUiLang(v)
  open.value = false
}
const current = () => SITE_LANGS.find((l) => l.v === locale.value) ?? SITE_LANGS[0]
const onDoc = (e: MouseEvent) => { if (root.value && !root.value.contains(e.target as Node)) open.value = false }
onMounted(() => document.addEventListener('click', onDoc))
onBeforeUnmount(() => document.removeEventListener('click', onDoc))
</script>

<template>
  <div v-if="compact" ref="root" class="relative">
    <button
      type="button" class="press inline-flex h-10 items-center gap-1.5 rounded-full px-3 text-small font-semibold text-muted hover:bg-surface-2 hover:text-ink"
      :aria-expanded="open" aria-haspopup="listbox" aria-label="Language · Тіл · Язык" @click="open = !open"
    >
      <Globe class="size-4.5" aria-hidden="true" /> {{ current().short }}
    </button>
    <ul v-if="open" role="listbox" class="absolute right-0 z-50 mt-2 w-44 overflow-hidden rounded-2xl bg-surface p-1.5 shadow-soft ring-1 ring-line">
      <li v-for="l in SITE_LANGS" :key="l.v">
        <button
          type="button" role="option" :lang="l.v" :aria-selected="locale === l.v"
          class="press flex h-11 w-full items-center justify-between rounded-xl px-3 text-small font-semibold hover:bg-surface-2"
          :class="locale === l.v ? 'text-primary' : 'text-ink'" @click="pick(l.v)"
        >
          {{ l.name }} <Check v-if="locale === l.v" class="size-4" aria-hidden="true" />
        </button>
      </li>
    </ul>
  </div>
  <div v-else class="inline-flex items-center rounded-full bg-surface-2 p-1" role="group" aria-label="Language · Тіл · Язык">
    <button
      v-for="l in SITE_LANGS" :key="l.v" type="button" :lang="l.v" :aria-label="l.name" :aria-pressed="locale === l.v"
      class="press h-10 min-w-11 rounded-full px-2.5 text-small font-semibold"
      :class="locale === l.v ? 'lang-on bg-primary text-on-primary' : 'text-ink'"
      @click="pick(l.v)"
    >{{ l.short }}</button>
  </div>
</template>
