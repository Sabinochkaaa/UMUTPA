<script setup lang="ts">
// 4.12 Отчёт: День | Неделя, кольцо, вывод агента, сделано/пропущено, неделя по дням, отправка в семейный чат.
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { Check, ChevronRight, Send, Sparkles, Stethoscope, X } from 'lucide-vue-next'
import { api, ApiError } from '../../api'
import type { DoneItem, Report, UiLang } from '../../api/types'
import { haptic } from '../../composables/useTelegram'
import { useFormat } from '../../composables/useFormat'
import { shortTime } from '../../lib/time'
import PageTitle from '../../components/ui/PageTitle.vue'
import Button from '../../components/ui/Button.vue'
import ErrorText from '../../components/ui/ErrorText.vue'
import Skeleton from '../../components/ui/Skeleton.vue'
import ProgressRing from '../../components/report/ProgressRing.vue'
import WeekChart from '../../components/report/WeekChart.vue'

type Period = 'day' | 'week'
const { t, locale } = useI18n()
const route = useRoute()
const router = useRouter()
const { dateShort } = useFormat()

const period = ref<Period>(route.query.period === 'week' ? 'week' : 'day')
const report = ref<Report | null>(null)
const error = ref<string | null>(null)
const sending = ref(false)
const sent = ref(false)
const sendError = ref<string | null>(null)
const showAllDone = ref(false)

let seq = 0
async function load() {
  const my = ++seq
  error.value = null
  try {
    const r = await api.report(period.value, locale.value as UiLang)
    if (my === seq) report.value = r
  } catch {
    if (my === seq) error.value = t('more.load_error')
  }
}
watch([period, locale], () => { showAllDone.value = false; sent.value = false; load() }, { immediate: true })
watch(() => route.query.period, (p) => { period.value = p === 'week' ? 'week' : 'day' })

function setPeriod(p: Period) {
  if (p === period.value) return
  haptic.select()
  report.value = null
  router.replace({ query: { ...route.query, period: p } })
  period.value = p
}

const doneCount = computed(() => report.value?.done.length ?? 0)
const total = computed(() => report.value?.total ?? 0)
const doneList = computed(() => {
  const l = report.value?.done ?? []
  return showAllDone.value ? l : l.slice(0, 8)
})
const byLabel = (d: DoneItem) => {
  if (d.by === 'relative') return d.by_name ? `${t('report.by.relative')} (${d.by_name})` : t('report.by.relative')
  return d.by ? t(`report.by.${d.by}`) : ''
}
const when = (date: string, time: string) => (period.value === 'week' ? `${dateShort(date)}, ${shortTime(time)}` : shortTime(time))

async function send() {
  sending.value = true
  sendError.value = null
  try {
    await api.sendReport(period.value)
    sent.value = true
    haptic.success()
  } catch (e) {
    haptic.error()
    sendError.value = e instanceof ApiError && e.status === 0 ? t('error.network') : t('error.save')
  } finally {
    sending.value = false
  }
}
</script>

<template>
  <div class="px-5 pt-8 lg:px-0 lg:pt-0">
    <PageTitle :title="t('nav.report')" />

    <div class="mb-6 inline-flex rounded-full bg-surface-2 p-1" role="tablist" :aria-label="t('nav.report')">
      <button v-for="p in (['day', 'week'] as const)" :key="p" type="button" role="tab" :aria-selected="period === p"
        class="press h-12 min-w-24 rounded-full px-5 text-small font-semibold transition-colors duration-200 ease-soft"
        :class="period === p ? 'nav-pill bg-primary text-on-primary shadow-[0_6px_14px_-8px_rgb(91_95_239/0.7)]' : 'text-ink hover:text-primary'" @click="setPeriod(p)">
        {{ p === 'day' ? t('schedule.day') : t('schedule.week') }}
      </button>
    </div>

    <div v-if="error" class="rounded-card bg-surface shadow-soft p-5">
      <ErrorText :text="error" />
      <Button class="mt-4" variant="secondary" @click="load">{{ t('common.retry') }}</Button>
    </div>

    <div v-else-if="!report" class="space-y-3">
      <Skeleton :rows="1" h="h-36" />
      <Skeleton :rows="2" h="h-28" />
    </div>

    <div v-else class="grid gap-4 lg:grid-cols-2 lg:items-start">
      <div class="stagger space-y-4">
        <!-- кольцо -->
        <section class="flex items-center gap-5 rounded-card bg-surface shadow-soft p-5" :aria-label="t('report.ring', { m: doneCount, n: total })">
          <ProgressRing :done="doneCount" :total="total" />
          <div aria-hidden="true">
            <p class="tabular text-display"><span v-count="doneCount">{{ doneCount }}</span> / <span v-count="total">{{ total }}</span></p>
            <p class="text-body text-muted">{{ t('status.done').toLowerCase() }}</p>
            <p v-if="report.late" class="mx-pop mt-1 inline-flex [animation-delay:500ms] rounded-full bg-amber px-2.5 py-0.5 text-caption font-semibold text-amber-ink">{{ t('report.late_n', { n: report.late }) }}</p>
          </div>
        </section>

        <!-- вывод агента -->
        <section class="rounded-card bg-indigo-soft p-5 text-ink">
          <h2 class="flex items-center gap-2 text-h3"><Sparkles class="size-5 text-indigo animate-glow" aria-hidden="true" /> {{ t('report.summary') }}</h2>
          <p v-if="report.summary" class="mt-3 text-body">{{ report.summary }}</p>
          <p v-else class="mt-3 text-body text-muted">{{ t('report.agent_down') }}</p>
          <p class="mt-3 text-caption text-muted">{{ report.disclaimer || t('report.disclaimer') }}</p>
        </section>

        <!-- сводка для врача и ранние признаки за 30 дней -->
        <RouterLink to="/app/doctor" class="press card-link flex items-center gap-4 rounded-card bg-surface shadow-soft p-5 text-ink no-underline" data-test="doctor-link">
          <Stethoscope class="size-7 shrink-0 text-indigo" aria-hidden="true" />
          <span class="min-w-0 flex-1">
            <span class="block text-h3 font-semibold">{{ t('doctor.title') }}</span>
            <span class="block text-small text-muted">{{ t('doctor.link_hint') }}</span>
          </span>
          <ChevronRight class="chev-nudge size-5 shrink-0 text-faint" aria-hidden="true" />
        </RouterLink>

        <section v-if="period === 'week' || report.bars.length" class="rounded-card bg-surface shadow-soft p-5">
          <h2 class="mb-4 text-h3">{{ t('more.week_chart') }}</h2>
          <WeekChart :bars="report.bars" :today="report.end" />
        </section>
      </div>

      <div class="stagger space-y-4">
        <p v-if="total === 0" class="rounded-card bg-surface shadow-soft p-5 text-body text-muted">{{ t('more.report_empty') }}</p>

        <!-- сделано -->
        <section class="rounded-card bg-surface shadow-soft p-5">
          <h2 class="text-h2">{{ t('status.done') }}</h2>
          <ul v-if="report.done.length" class="mt-3 divide-y divide-line">
            <li v-for="(d, i) in doneList" :key="`${d.task_id}-${d.date}-${i}`" class="flex items-start gap-3 py-3">
              <span class="mt-0.5 grid size-7 shrink-0 place-items-center rounded-full text-ink" :class="d.late ? 'bg-amber' : 'bg-lime'"><Check class="mx-tick size-4" :style="{ animationDelay: `${300 + Math.min(i, 10) * 45}ms` }" :stroke-width="3" aria-hidden="true" /></span>
              <p class="min-w-0 text-body">
                <span class="font-semibold">{{ d.title }}</span>
                <span class="tabular text-muted"> · {{ when(d.date, d.confirmed) }}<template v-if="byLabel(d)"> · {{ byLabel(d) }}</template></span>
                <span v-if="d.late" class="ml-1.5 inline-flex rounded-full bg-amber px-2 py-0.5 align-middle text-caption font-semibold text-amber-ink">{{ t('report.late') }}</span>
              </p>
            </li>
          </ul>
          <p v-else class="mt-2 text-body text-muted">{{ t('more.done_none') }}</p>
          <Button v-if="!showAllDone && report.done.length > 8" class="mt-2" variant="ghost" size="sm" @click="showAllDone = true">
            {{ t('more.show_all', { n: report.done.length }) }}
          </Button>
        </section>

        <!-- пропущено -->
        <section class="rounded-card bg-surface shadow-soft p-5">
          <h2 class="text-h2">{{ t('status.missed') }}</h2>
          <ul v-if="report.missed.length" class="mt-3 divide-y divide-line">
            <li v-for="(m, i) in report.missed" :key="`${m.task_id}-${m.date}-${i}`" class="flex items-start gap-3 py-3">
              <span class="mt-0.5 grid size-7 shrink-0 place-items-center rounded-full bg-coral text-coral-ink"><X class="size-4" :stroke-width="3" aria-hidden="true" /></span>
              <p class="min-w-0 text-body">
                <span class="font-semibold">{{ m.title }}</span>
                <span class="tabular text-muted"> · {{ when(m.date, m.scheduled) }}<template v-if="m.notified.length"> · {{ t('report.notified', { names: m.notified.join(', ') }) }}</template></span>
              </p>
            </li>
          </ul>
          <p v-else class="mt-2 flex items-center gap-2 text-body text-lime-ink font-medium"><Check class="size-5" aria-hidden="true" /> {{ t('more.missed_none') }}</p>
        </section>

        <div class="pt-2">
          <Button block :variant="sent ? 'lime' : 'primary'" :loading="sending" @click="send">
            <Check v-if="sent" class="mx-tick size-5" /><Send v-else class="size-5" />
            {{ sent ? t('more.report_sent') : t('report.send') }}
          </Button>
          <ErrorText :text="sendError" />
        </div>
      </div>
    </div>
  </div>
</template>
