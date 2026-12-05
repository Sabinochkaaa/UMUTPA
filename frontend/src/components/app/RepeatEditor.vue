<script setup lang="ts">
// Повтор: Күн сайын · Апта күндері бойынша (чипы дней) · Бір рет (дата).
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Repeat } from '../../api/types'
import Chip from '../ui/Chip.vue'

const model = defineModel<Repeat>({ required: true })
const props = defineProps<{ today: string; warn?: boolean; warnDate?: boolean }>()
const { t } = useI18n()

const kind = computed(() => model.value.type)
function setKind(k: Repeat['type']) {
  if (k === model.value.type) return
  if (k === 'daily') model.value = { type: 'daily' }
  else if (k === 'weekly') model.value = { type: 'weekly', days: [1, 2, 3, 4, 5] }
  else model.value = { type: 'once', date: props.today }
}
function toggleDay(d: number) {
  if (model.value.type !== 'weekly') return
  const days = model.value.days.includes(d) ? model.value.days.filter((x) => x !== d) : [...model.value.days, d].sort()
  model.value = { type: 'weekly', days }
}
const date = computed({
  get: () => (model.value.type === 'once' ? model.value.date : props.today),
  set: (v: string) => { if (v) model.value = { type: 'once', date: v } },
})
</script>

<template>
  <div class="space-y-3">
    <div class="flex flex-wrap gap-2 rounded-tile" :class="warn && 'outline-2 outline-offset-4 outline-amber'">
      <Chip :active="kind === 'daily'" @click="setKind('daily')">{{ t('repeat.daily') }}</Chip>
      <Chip :active="kind === 'weekly'" @click="setKind('weekly')">{{ t('repeat.days') }}</Chip>
      <Chip :active="kind === 'once'" @click="setKind('once')">{{ t('repeat.once') }}</Chip>
    </div>
    <div v-if="model.type === 'weekly'" class="grid grid-cols-7 gap-1">
      <button
        v-for="d in 7" :key="d" type="button" :aria-pressed="model.days.includes(d)" :aria-label="t(`weekday.${d}`)"
        class="press h-12 rounded-full text-small font-semibold"
        :class="model.days.includes(d) ? 'bg-primary text-on-primary' : 'bg-surface-2 text-ink'"
        @click="toggleDay(d)"
      >{{ t(`weekday_short.${d}`) }}</button>
    </div>
    <label v-if="model.type === 'once'" class="block">
      <span class="mb-1 block text-caption font-medium text-muted">{{ t('core.date') }}</span>
      <input v-model="date" type="date" class="h-12 w-full rounded-thumb border-[1.5px] bg-surface-2 px-3 text-ink" :class="warnDate ? 'border-amber' : 'border-transparent'" />
    </label>
  </div>
</template>
