<script setup lang="ts">
// Неделя: 7 столбиков «сделано» (lime) над «пропущено» (coral), числа подписаны прямо на столбиках,
// у пропусков ещё и штриховка — смысл не держится только на цвете. Для скринридера — таблица.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { Check, X } from 'lucide-vue-next'
import type { DayBar } from '../../api/types'
import { weekdayIso } from '../../lib/time'

const props = defineProps<{ bars: DayBar[]; today: string }>()
const { t } = useI18n()
const max = computed(() => Math.max(1, ...props.bars.map((b) => b.done + b.missed)))
const H = 120 // px высоты области столбиков
const rows = computed(() => props.bars.map((b) => ({
  ...b,
  wd: weekdayIso(b.date),
  label: t(`weekday_short.${weekdayIso(b.date)}`),
  hDone: Math.round((b.done / max.value) * H),
  hMissed: Math.round((b.missed / max.value) * H),
})))
</script>

<template>
  <figure>
    <div class="flex items-end justify-between gap-1.5 sm:gap-3" aria-hidden="true">
      <div v-for="(r, i) in rows" :key="r.date" class="flex min-w-0 flex-1 flex-col items-center">
        <div class="bar-grow flex w-full max-w-11 flex-col justify-end" :style="{ height: `${H + 4}px`, '--d': `${120 + i * 60}ms` }">
          <div v-if="r.missed" class="missed grid w-full place-items-center rounded-t-[10px] text-caption font-bold text-ink" :class="{ 'rounded-b-[10px]': !r.done }" :style="{ height: `${Math.max(r.hMissed, 22)}px` }">{{ r.missed }}</div>
          <div v-if="r.done" class="grid w-full place-items-center bg-lime text-caption font-bold text-ink" :class="[r.missed ? 'mt-0.5 rounded-b-[10px]' : 'rounded-[10px]']" :style="{ height: `${Math.max(r.hDone, 22)}px` }">{{ r.done }}</div>
          <div v-if="!r.done && !r.missed" class="h-1 w-full rounded-full bg-line" />
        </div>
        <span class="mt-2 text-caption" :class="r.date === today ? 'font-bold text-ink' : 'text-muted'">{{ r.label }}</span>
      </div>
    </div>
    <figcaption class="mt-4 flex flex-wrap gap-x-5 gap-y-2 text-small">
      <span class="inline-flex items-center gap-2"><span class="grid size-5 place-items-center rounded-md bg-lime text-ink"><Check class="size-3.5" :stroke-width="3" /></span>{{ t('status.done') }}</span>
      <span class="inline-flex items-center gap-2"><span class="missed grid size-5 place-items-center rounded-md text-ink"><X class="size-3.5" :stroke-width="3" /></span>{{ t('status.missed') }}</span>
    </figcaption>
    <div class="sr-only"><table>
      <caption>{{ t('more.week_chart') }}</caption>
      <tbody>
        <tr v-for="r in rows" :key="r.date"><td>{{ t('more.chart_day', { day: t(`weekday.${r.wd}`), done: r.done, missed: r.missed }) }}</td></tr>
      </tbody>
    </table></div>
  </figure>
</template>

<style scoped>
.missed {
  background-color: var(--color-coral);
  background-image: repeating-linear-gradient(135deg, rgb(17 17 17 / 0.14) 0 3px, transparent 3px 8px);
}
</style>
