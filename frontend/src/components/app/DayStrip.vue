<script setup lang="ts">
// Полоса дней недели: (Дс 30) (Сс 1) … Выбранный день чёрный; сегодня отмечен точкой.
import { useI18n } from 'vue-i18n'
import { weekdayIso } from '../../lib/time'
import { haptic } from '../../composables/useTelegram'

defineProps<{ days: string[]; selected: string; today: string }>()
const emit = defineEmits<{ select: [day: string] }>()
const { t } = useI18n()
const dayNum = (d: string) => Number(d.slice(8, 10))
</script>

<template>
  <div class="grid grid-cols-7 gap-1 min-[380px]:gap-1.5">
    <button
      v-for="d in days" :key="d" type="button"
      class="press relative flex h-16 flex-col items-center justify-center rounded-full text-ink"
      :class="d === selected ? 'bg-primary text-on-primary' : 'bg-surface'"
      :aria-pressed="d === selected" :aria-current="d === today ? 'date' : undefined"
      :aria-label="`${t(`weekday.${weekdayIso(d)}`)}, ${dayNum(d)} ${t(`month.${Number(d.slice(5, 7))}`)}`"
      @click="haptic.select(); emit('select', d)"
    >
      <span class="text-caption font-medium" :class="d === selected ? 'opacity-80' : 'text-muted'">{{ t(`weekday_short.${weekdayIso(d)}`) }}</span>
      <span class="text-body font-bold tabular">{{ dayNum(d) }}</span>
      <span v-if="d === today && d !== selected" class="absolute bottom-1.5 size-1.5 rounded-full bg-indigo" aria-hidden="true" />
    </button>
  </div>
</template>
