<script setup lang="ts">
// «Телефон на связи»: Байланыста · 1 мин бұрын / Байланыс жоқ · соңғы сигнал … / Экран әлі ашылмаған.
// Цвет точки дублируется словами.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Family } from '../../api/types'
import { useFormat } from '../../composables/useFormat'
import { localParts } from '../../lib/time'

const props = defineProps<{ family: Family; light?: boolean }>()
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
const dot = computed(() => ({ online: props.light ? 'bg-emerald-500' : 'bg-emerald-300', offline: 'bg-coral-strong', never: props.light ? 'bg-faint' : 'bg-white/60' })[props.family.phone_status])
// light — на белой карточке (компьютер): мягкая подложка по статусу вместо стекла на индиго
const pill = computed(() => !props.light ? 'bg-white/20 text-white backdrop-blur-md' : ({ online: 'bg-lime text-lime-ink', offline: 'bg-coral text-coral-ink', never: 'bg-surface-2 text-muted' })[props.family.phone_status])
</script>

<template>
  <span class="inline-flex min-h-8 max-w-full items-center gap-2 rounded-full px-3 py-1 font-semibold" :class="[pill, light ? 'text-[0.75rem] leading-4' : 'text-caption']" role="status">
    <span class="relative flex size-2.5 shrink-0">
      <span v-if="family.phone_status === 'online'" class="absolute inset-0 animate-ping rounded-full opacity-60" :class="light ? 'bg-emerald-500' : 'bg-emerald-300'" />
      <span class="relative size-2.5 rounded-full" :class="dot" />
    </span>
    <span class="min-w-0">{{ text }}</span>
  </span>
</template>
