<script setup lang="ts">
// Сводка для врача за 30 дней и «Ранние признаки»: что изменилось за последнюю неделю по сравнению
// с тремя предыдущими. Цифры считает код, ИИ только пишет короткое резюме и вопросы к врачу. Диагнозов нет.
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { AlertTriangle, CheckCircle2, Printer, Stethoscope } from 'lucide-vue-next'
import { api } from '../../api'
import type { Insights, Talk, UiLang } from '../../api/types'
import { useFormat } from '../../composables/useFormat'
import PageTitle from '../../components/ui/PageTitle.vue'
import Button from '../../components/ui/Button.vue'
import ErrorText from '../../components/ui/ErrorText.vue'
import Skeleton from '../../components/ui/Skeleton.vue'

const { t, locale } = useI18n()
const { dateShort, hmm } = useFormat()
const tz = Intl.DateTimeFormat().resolvedOptions().timeZone

const data = ref<Insights | null>(null)
const talks = ref<Talk[]>([])
const error = ref<string | null>(null)

async function load() {
  error.value = null
  data.value = null
  try {
    const [ins, tk] = await Promise.all([api.insights(locale.value as UiLang), api.talks(7).catch(() => [] as Talk[])])
    data.value = ins
    talks.value = tk
  } catch {
    error.value = t('more.load_error')
  }
}
watch(locale, load, { immediate: true })

const alerts = computed(() => (data.value?.signals ?? []).filter((s) => s.kind !== 'stable'))
const pct = (n: number, d: number) => (d ? Math.round((100 * n) / d) : 0)
const print = () => window.print()
</script>

<template>
  <div class="doctor px-5 pt-8 lg:px-0 lg:pt-0">
    <PageTitle :title="t('doctor.title')" />
    <p class="-mt-2 mb-5 text-body text-muted">{{ t('doctor.lead') }}</p>

    <div v-if="error" class="rounded-card bg-surface shadow-soft p-5">
      <ErrorText :text="error" />
      <Button class="mt-4" variant="secondary" @click="load">{{ t('common.retry') }}</Button>
    </div>

    <div v-else-if="!data" class="space-y-3">
      <Skeleton :rows="1" h="h-28" />
      <Skeleton :rows="2" h="h-40" />
    </div>

    <div v-else class="grid gap-4 lg:grid-cols-2 lg:items-start">
      <div class="stagger space-y-4">
        <!-- ранние признаки -->
        <section class="rounded-card bg-surface shadow-soft p-5" data-test="signals">
          <h2 class="text-h3 font-semibold">{{ t('doctor.signals') }}</h2>
          <p class="mt-1 text-small text-muted">{{ t('doctor.signals_hint') }}</p>
          <ul v-if="alerts.length" class="stagger mt-3 space-y-2">
            <li v-for="s in alerts" :key="s.kind" class="flex gap-3 rounded-card bg-amber p-3 text-body">
              <AlertTriangle :size="22" class="mt-0.5 shrink-0 text-amber-ink" aria-hidden="true" />
              <span>{{ s.text }}</span>
            </li>
          </ul>
          <p v-else class="mx-pop mt-3 flex gap-3 rounded-card bg-lime text-lime-ink p-3 text-body">
            <CheckCircle2 :size="22" class="mt-0.5 shrink-0" aria-hidden="true" />
            <span>{{ data.signals[0]?.text || t('doctor.stable') }}</span>
          </p>
        </section>

        <!-- резюме и вопросы врачу -->
        <section class="rounded-card bg-surface shadow-soft p-5">
          <h2 class="flex items-center gap-2 text-h3 font-semibold"><Stethoscope :size="22" aria-hidden="true" />{{ t('doctor.summary') }}</h2>
          <p class="mt-1 text-small text-muted tabular">{{ dateShort(data.start.slice(0, 10)) }} — {{ dateShort(data.end.slice(0, 10)) }}</p>
          <p class="mt-3 text-body">{{ data.summary }}</p>
          <h3 v-if="data.questions.length" class="mt-4 font-semibold">{{ t('doctor.questions') }}</h3>
          <ol class="mt-2 list-decimal space-y-1 pl-6 text-body">
            <li v-for="q in data.questions" :key="q">{{ q }}</li>
          </ol>
          <p class="mt-4 text-caption text-muted">{{ data.disclaimer }}</p>
        </section>

        <!-- частые вопросы близкого -->
        <section v-if="data.frequent.length" class="rounded-card bg-surface shadow-soft p-5">
          <h2 class="text-h3 font-semibold">{{ t('doctor.frequent') }}</h2>
          <ul class="mt-3 space-y-1 text-body">
            <li v-for="f in data.frequent" :key="f.text" class="flex justify-between gap-3">
              <span>«{{ f.text }}»</span><span class="tabular text-muted">× {{ f.count }}</span>
            </li>
          </ul>
        </section>
      </div>

      <div class="stagger space-y-4">
        <!-- выполнение по задачам -->
        <section class="rounded-card bg-surface shadow-soft p-5">
          <h2 class="text-h3 font-semibold">{{ t('doctor.adherence') }}</h2>
          <p class="mt-1 text-small text-muted">{{ t('doctor.total', { done: data.done, total: data.total, p: pct(data.done, data.total), missed: data.missed }) }}</p>
          <table class="mt-3 w-full text-small">
            <thead class="text-left text-muted">
              <tr><th class="py-1 font-medium">{{ t('doctor.task') }}</th><th class="py-1 text-right font-medium">%</th><th class="py-1 text-right font-medium">{{ t('doctor.missed') }}</th><th class="py-1 text-right font-medium">{{ t('doctor.late') }}</th></tr>
            </thead>
            <tbody>
              <tr v-for="(r, i) in data.tasks" :key="r.title" class="border-t border-line">
                <td class="py-2 pr-2">
                  {{ r.title }}
                  <!-- полоска выполнения растёт от нуля; число рядом остаётся главным -->
                  <span class="mt-1.5 block h-1.5 overflow-hidden rounded-full bg-surface-2 print:hidden" aria-hidden="true">
                    <span class="bar-grow-x block h-full rounded-full" :class="r.rate < 70 ? 'bg-coral-strong' : 'bg-primary-2'" :style="{ width: `${Math.max(0, Math.min(100, r.rate))}%`, '--d': `${200 + i * 70}ms` }" />
                  </span>
                </td>
                <td v-count="r.rate" class="py-2 text-right align-top tabular" :class="r.rate < 70 ? 'font-semibold text-coral-ink' : ''">{{ r.rate }}</td>
                <td class="py-2 text-right align-top tabular">{{ r.missed }}</td>
                <td class="py-2 text-right align-top tabular">{{ r.late }}</td>
              </tr>
            </tbody>
          </table>
        </section>

        <!-- по неделям -->
        <section class="rounded-card bg-surface shadow-soft p-5">
          <h2 class="text-h3 font-semibold">{{ t('doctor.weeks') }}</h2>
          <table class="mt-3 w-full text-small">
            <thead class="text-left text-caption leading-tight text-muted">
              <tr>
                <th class="py-1 font-medium">{{ t('doctor.week') }}</th><th class="py-1 text-right font-medium">%</th>
                <th class="py-1 text-right font-medium">{{ t('doctor.delay') }}</th><th class="py-1 pl-2 text-right font-medium">{{ t('doctor.asked') }}</th>
                <th class="py-1 pl-2 text-right font-medium">{{ t('doctor.alarm') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="w in data.weeks" :key="w.start" class="row-hover border-t border-line">
                <td class="whitespace-nowrap py-2 pr-2 tabular">{{ dateShort(w.start.slice(0, 10)) }}</td>
                <td v-count="pct(w.done, w.total)" class="py-2 text-right tabular">{{ pct(w.done, w.total) }}</td>
                <td class="py-2 text-right tabular">{{ w.delay_min ?? '—' }}</td>
                <td class="py-2 text-right tabular">{{ w.questions }}</td>
                <td class="py-2 text-right tabular">{{ w.distress + w.outside }}</td>
              </tr>
            </tbody>
          </table>
        </section>

        <!-- разговоры за неделю -->
        <section class="rounded-card bg-surface shadow-soft p-5 print:hidden">
          <h2 class="text-h3 font-semibold">{{ t('doctor.talks') }}</h2>
          <p v-if="!talks.length" class="mt-2 text-body text-muted">{{ t('doctor.no_talks') }}</p>
          <ul class="mt-3 space-y-3">
            <li v-for="x in talks.slice(0, 15)" :key="x.at + x.said" class="rounded-card p-3" :class="x.distress ? 'bg-coral' : 'bg-surface-2'">
              <p class="text-caption text-muted tabular">
                {{ dateShort(x.at.slice(0, 10)) }} {{ hmm(x.at, tz) }} · {{ x.mode === 'ask' ? t('doctor.mode_ask') : t('doctor.mode_talk') }}
                <span v-if="x.distress" class="font-semibold text-coral-ink"> · {{ t('doctor.distress') }}</span>
              </p>
              <p v-if="x.said" class="mt-1 text-body">«{{ x.said }}»</p>
              <p class="mt-1 text-small text-muted">→ {{ x.answer }}</p>
            </li>
          </ul>
        </section>

        <Button class="print:hidden" variant="secondary" @click="print"><Printer :size="18" aria-hidden="true" />{{ t('doctor.print') }}</Button>
      </div>
    </div>
  </div>
</template>

<style scoped>
@media print {
  .doctor :deep(section) { break-inside: avoid; box-shadow: none; border: 1px solid #ddd; }
}
</style>
