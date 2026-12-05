<script setup lang="ts">
// Пилюля 28 px: иконка 16 px + слово. Цвет никогда не единственный носитель смысла.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { Check, Clock, BellRing, X, Circle } from 'lucide-vue-next'
import type { EventStatus } from '../../api/types'

const props = defineProps<{ status: EventStatus | null; time?: string | null; invert?: boolean }>()
const { t } = useI18n()
const s = computed(() => props.status ?? 'pending')
const icon = computed(() => ({ pending: Circle, reminded: BellRing, done: Check, snoozed: Clock, missed: X })[s.value])
</script>

<template>
  <span
    :key="s"
    class="mx-pop inline-flex h-7 shrink-0 items-center gap-1 rounded-full px-2.5 text-caption font-medium whitespace-nowrap tabular"
    :class="{
      'bg-surface-2 text-muted': s === 'pending',
      'bg-indigo-soft text-primary': s === 'reminded',
      'bg-lime text-lime-ink': s === 'done',
      'bg-amber text-amber-ink': s === 'snoozed',
      'bg-coral text-coral-ink': s === 'missed',
    }"
  >
    <component :is="icon" class="size-4" :class="s === 'done' ? 'mx-tick' : ''" :stroke-width="2.5" aria-hidden="true" />
    {{ t(`status.${s}`) }}<template v-if="time"> · {{ time }}</template>
  </span>
</template>
