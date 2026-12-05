<script setup lang="ts">
// Расписание (/app/schedule): Күн | Апта, полоса дней недели, день по частям (Таң / Күндіз / Кеш).
// Неделя: на телефоне списком по дням, от 768 px — семь колонок. Время в поясе семьи.
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { RouterLink } from 'vue-router'
import { ChevronLeft, ChevronRight } from 'lucide-vue-next'
import { api } from '../../api'
import type { ScheduleItem } from '../../api/types'
import { useSession } from '../../stores/session'
import { useFormat } from '../../composables/useFormat'
import { usePolling } from '../../composables/usePolling'
import { haptic } from '../../composables/useTelegram'
import { addDays, localParts, partOfDay, weekdayIso, zonedToUtc } from '../../lib/time'
import PageTitle from '../../components/ui/PageTitle.vue'
import Skeleton from '../../components/ui/Skeleton.vue'
import Button from '../../components/ui/Button.vue'
import DayStrip from '../../components/app/DayStrip.vue'
import ScheduleRow from '../../components/app/ScheduleRow.vue'
import StatusMini from '../../components/app/StatusMini.vue'

const { t } = useI18n()
const f = useFormat()
const session = useSession()
const tz = computed(() => session.family!.tz)

const today = ref(localParts(new Date(), tz.value).date)
const selected = ref(today.value)
const mode = ref<'day' | 'week'>('day')
const weekStart = computed(() => addDays(selected.value, 1 - weekdayIso(selected.value)))
const days = computed(() => Array.from({ length: 7 }, (_, i) => addDays(weekStart.value, i)))

const cache = ref<Record<string, ScheduleItem[]>>({})
const failed = ref(false)
const items = computed(() => cache.value[weekStart.value] ?? null)

async function load() {
  const ws = weekStart.value
  today.value = localParts(new Date(), tz.value).date
  try {
    const from = zonedToUtc(ws, '00:00', tz.value).toISOString()
    const to = zonedToUtc(addDays(ws, 7), '00:00', tz.value).toISOString()
    cache.value[ws] = await api.schedule(from, to)
    failed.value = false
  } catch (e) {
    if (!cache.value[ws]) failed.value = true
    throw e
  }
}
const { run } = usePolling(load, 30_000)
watch(weekStart, () => run())

const byDay = computed(() => {
  const out: Record<string, ScheduleItem[]> = {}
  for (const d of days.value) out[d] = []
  for (const i of items.value ?? []) {
    const d = localParts(new Date(i.scheduled_at), tz.value).date
    out[d]?.push(i)
  }
  return out
})

const PARTS = ['morning', 'day', 'evening', 'night'] as const
const dayGroups = computed(() => {
  const list = byDay.value[selected.value] ?? []
  return PARTS.map((p) => ({ part: p, items: list.filter((i) => partOfDay(localParts(new Date(i.scheduled_at), tz.value).hour) === p) }))
    .filter((g) => g.items.length)
})

// Статус виден на прошедших днях и сегодня; на будущих — только план
const showStatus = (day: string) => day <= today.value

function shiftWeek(n: number) {
  haptic.select()
  selected.value = addDays(selected.value, 7 * n)
}
function setMode(m: 'day' | 'week') {
  if (mode.value !== m) haptic.select()
  mode.value = m
}
const dayTitle = (d: string) => `${t(`weekday.${weekdayIso(d)}`)}, ${f.dateShort(d)}`
</script>

<template>
  <div class="px-5 pt-6 lg:px-0 lg:pt-0">
    <PageTitle :title="t('nav.schedule')" />

    <div class="flex items-center justify-between gap-2">
      <div class="inline-flex rounded-full bg-surface-2 p-1" role="tablist">
        <button
          v-for="m in (['day', 'week'] as const)" :key="m" type="button" role="tab" :aria-selected="mode === m"
          class="press h-10 rounded-full px-5 text-small font-semibold transition-colors duration-200 ease-soft"
          :class="mode === m ? 'nav-pill bg-primary text-on-primary shadow-[0_6px_14px_-8px_rgb(91_95_239/0.7)]' : 'text-ink hover:text-primary'"
          @click="setMode(m)"
        >{{ t(`schedule.${m}`) }}</button>
      </div>
      <div class="flex gap-1">
        <button type="button" class="press btn btn-white grid size-12 place-items-center rounded-full bg-surface shadow-soft" :aria-label="t('core.prev_week')" @click="shiftWeek(-1)"><ChevronLeft class="size-5" aria-hidden="true" /></button>
        <button type="button" class="press btn btn-white grid size-12 place-items-center rounded-full bg-surface shadow-soft" :aria-label="t('core.next_week')" @click="shiftWeek(1)"><ChevronRight class="size-5" aria-hidden="true" /></button>
      </div>
    </div>

    <DayStrip class="mt-4" :class="mode === 'week' && 'md:hidden'" :days="days" :selected="selected" :today="today" @select="(d) => { selected = d; mode = 'day' }" />

    <div class="mt-6">
      <Skeleton v-if="!items && !failed" :rows="4" h="h-16" />

      <div v-else-if="!items" class="rounded-card bg-surface shadow-soft p-5 text-center">
        <p class="text-body">{{ t('core.load_error') }}</p>
        <Button class="mt-4" variant="secondary" @click="run()">{{ t('common.retry') }}</Button>
      </div>

      <!-- день -->
      <template v-else-if="mode === 'day'">
        <p class="mb-4 text-small font-medium text-muted">{{ dayTitle(selected) }}</p>
        <div v-if="!dayGroups.length" class="flex flex-col items-center rounded-card bg-surface shadow-soft px-6 py-10 text-center">
          <img src="/icons/calendar.webp" alt="" width="72" height="72" class="sun-float" />
          <p class="mt-3 text-body text-muted">{{ t('schedule.empty_day') }}</p>
          <RouterLink to="/app/add" class="press btn btn-primary mt-4 inline-flex min-h-12 items-center rounded-full bg-primary px-5 text-small font-semibold text-on-primary">{{ t('nav.add') }}</RouterLink>
        </div>
        <section v-for="g in dayGroups" :key="g.part" class="mb-8">
          <h2 class="mb-3 text-h2">{{ t(`part.${g.part}`) }}</h2>
          <div class="stagger grid grid-cols-1 gap-2 md:grid-cols-2">
            <ScheduleRow v-for="i in g.items" :key="`${i.task.id}-${i.scheduled_at}`" :item="i" :tz="tz" :show-status="showStatus(selected)" />
          </div>
        </section>
      </template>

      <!-- неделя -->
      <template v-else>
        <!-- телефон: по дням -->
        <div class="space-y-6 md:hidden">
          <section v-for="d in days" :key="d">
            <h2 class="mb-2 text-h3" :class="d === today && 'text-indigo'">{{ dayTitle(d) }}</h2>
            <p v-if="!byDay[d].length" class="rounded-tile bg-surface shadow-soft px-4 py-4 text-small text-muted">{{ t('schedule.empty_day') }}</p>
            <div v-else class="stagger space-y-2">
              <ScheduleRow v-for="i in byDay[d]" :key="`${i.task.id}-${i.scheduled_at}`" :item="i" :tz="tz" :show-status="showStatus(d)" />
            </div>
          </section>
        </div>
        <!-- от 768 px: семь колонок -->
        <div class="stagger hidden grid-cols-7 gap-2 md:grid">
          <section v-for="d in days" :key="d" class="min-w-0">
            <button
              type="button" class="press btn mb-2 flex w-full flex-col items-center rounded-tile py-2"
              :class="d === today ? 'bg-primary text-on-primary shadow-[0_8px_18px_-10px_rgb(91_95_239/0.8)]' : 'bg-surface shadow-soft hover:bg-indigo-soft'"
              @click="selected = d; mode = 'day'"
            >
              <span class="text-caption font-medium opacity-80">{{ t(`weekday_short.${weekdayIso(d)}`) }}</span>
              <span class="text-h3 tabular">{{ Number(d.slice(8, 10)) }}</span>
            </button>
            <p v-if="!byDay[d].length" class="px-1 text-caption text-muted">{{ t('schedule.empty_day') }}</p>
            <div class="space-y-1.5">
              <RouterLink v-for="i in byDay[d]" :key="`${i.task.id}-${i.scheduled_at}`" :to="`/app/tasks/${i.task.id}`" class="press card-link block rounded-thumb bg-surface shadow-soft p-2 text-ink">
                <span class="block text-caption font-semibold text-muted tabular">{{ f.hhmm(i.scheduled_at, tz) }}</span>
                <span class="block text-small font-semibold break-words">{{ i.task.title }}</span>
                <StatusMini v-if="showStatus(d)" class="mt-1" :status="i.event?.status ?? null" />
              </RouterLink>
            </div>
          </section>
        </div>
      </template>
    </div>
  </div>
</template>
