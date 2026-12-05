<script setup lang="ts">
// «Телефон на связи»: Байланыста · 1 мин бұрын / Байланыс жоқ · соңғы сигнал … / Экран әлі ашылмаған.
// Цвет точки дублируется словами.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Family } from '../../api/types'
import { useFormat } from '../../composables/useFormat'
import { localParts } from '../../lib/time'

const props = defineProps<{ family: Family }>()
const { t } = useI18n()
const f = useFormat()

const text = computed(() => {
  const fam = props.family
  if (fam.phone_status === 'never' || !fam.last_seen_at) return t('phone.never')
  if (fam.phone_status === 'online') return t('phone.online', { ago: f.ago(fam.last_seen_at) })
  const seen = new Date(fam.last_seen_at)
  const sameDay = localParts(seen, fam.tz).date === localParts(new Date(), fam.tz).date
  const time = f.hmm(fam.last_seen_at, fam.tz)
  return t('phone.offline', { time: sameDay ? time : `${f.dateShort(localParts(seen, fam.tz).date)}, ${time}` })
})
const dot = computed(() => ({ online: 'bg-lime', offline: 'bg-coral', never: 'bg-white/60' })[props.family.phone_status])
</script>

<template>
  <span class="inline-flex min-h-8 max-w-full items-center gap-2 rounded-full bg-white/20 px-3 py-1 text-caption font-semibold text-white backdrop-blur-md" role="status">
    <span class="relative flex size-2.5 shrink-0">
      <span v-if="family.phone_status === 'online'" class="absolute inset-0 animate-ping rounded-full bg-lime opacity-60" />
      <span class="relative size-2.5 rounded-full" :class="dot" />
    </span>
    <span class="min-w-0">{{ text }}</span>
  </span>
</template>
