<script setup lang="ts">
// Рейтинг волонтёров: публичная страница. Только имя, район, поликлиника и дни помощи — данных семей нет.
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { Award, CalendarCheck, HandHeart, Medal, Trophy, Users } from 'lucide-vue-next'
import { careApi, type Rating, type RatingLevel } from '../api/pro'
import LangSwitch from '../components/auth/LangSwitch.vue'
import Button from '../components/ui/Button.vue'

const { t } = useI18n()
const data = ref<Rating | null>(null)
const failed = ref(false)
async function load() {
  failed.value = false
  try { data.value = await careApi.rating() } catch { failed.value = true }
}
onMounted(load)

const podium = computed(() => {
  const r = data.value?.rows ?? []
  // на пьедестале: 2-й, 1-й, 3-й
  return [r[1], r[0], r[2]].filter(Boolean)
})
const tone: Record<RatingLevel, string> = {
  gold: 'bg-amber text-amber-ink',
  silver: 'bg-surface-2 text-ink',
  bronze: 'bg-coral/60 text-coral-ink',
  starter: 'bg-indigo-soft text-primary',
}
const initials = (name: string) => name.split(/\s+/).slice(0, 2).map((w) => w.charAt(0)).join('').toUpperCase()
const step = (rank: number) => (rank === 1 ? 'h-36 sm:h-44' : rank === 2 ? 'h-28 sm:h-32' : 'h-20 sm:h-24')
</script>

<template>
  <div class="min-h-dvh bg-canvas">
    <div class="blob-bg pointer-events-none absolute inset-x-0 top-0 h-[420px] opacity-80" aria-hidden="true" />
    <div class="relative mx-auto max-w-4xl px-4 py-6 sm:py-8">
      <header class="flex items-center justify-between gap-3">
        <RouterLink to="/" class="flex items-center gap-2 text-h3 font-bold"><img src="/app-icon-192.png" alt="" class="size-9 rounded-xl" /> Umutpa</RouterLink>
        <LangSwitch compact />
      </header>

      <section class="mt-8 text-center">
        <span class="mx-bounce mx-auto grid size-16 place-items-center rounded-3xl bg-primary text-on-primary shadow-[0_12px_28px_-10px_rgb(91_95_239/0.7)]"><Trophy class="size-8" aria-hidden="true" /></span>
        <h1 class="mx-rise mt-4 text-display [--d:80ms]">{{ t('rating.title') }}</h1>
        <p class="mx-rise mx-auto mt-2 max-w-xl text-body text-muted [--d:140ms]">{{ t('rating.sub') }}</p>
        <div v-if="data" class="stagger mt-5 flex flex-wrap justify-center gap-2">
          <span class="inline-flex items-center gap-2 rounded-full bg-surface px-4 py-2 text-small font-semibold shadow-soft"><Users class="size-4 text-primary" aria-hidden="true" /> {{ t('rating.volunteers', { n: data.volunteers }) }}</span>
          <span class="inline-flex items-center gap-2 rounded-full bg-surface px-4 py-2 text-small font-semibold shadow-soft"><CalendarCheck class="size-4 text-lime-ink" aria-hidden="true" /> {{ t('rating.total_days', { n: data.total_days }) }}</span>
        </div>
      </section>

      <div v-if="failed" class="mt-10 rounded-card bg-surface p-6 text-center shadow-soft">
        <p class="text-body">{{ t('core.load_error') }}</p>
        <Button class="mt-4" variant="secondary" @click="load">{{ t('common.retry') }}</Button>
      </div>
      <div v-else-if="!data" class="mt-10 space-y-3"><div v-for="i in 4" :key="i" class="skeleton h-20 rounded-card" aria-hidden="true" /></div>
      <div v-else-if="!data.rows.length" class="mt-10 rounded-card bg-surface p-8 text-center shadow-soft">
        <HandHeart class="mx-auto size-10 text-primary" aria-hidden="true" />
        <p class="mt-3 text-h3">{{ t('rating.empty') }}</p>
      </div>
      <template v-else>
        <!-- пьедестал -->
        <ol class="stagger mt-10 grid grid-cols-3 items-end gap-2 sm:gap-4" :aria-label="t('rating.top')">
          <li v-for="r in podium" :key="r.volunteer_id" class="flex min-w-0 flex-col items-center text-center">
            <div class="mx-bounce relative" :style="{ '--d': `${r.rank === 1 ? 420 : r.rank === 2 ? 260 : 340}ms` }">
              <span class="grid size-14 place-items-center rounded-full text-h3 font-bold sm:size-20 sm:text-h2" :class="r.rank === 1 ? 'bg-primary text-on-primary ring-4 ring-amber' : 'bg-surface text-primary shadow-soft'">{{ initials(r.name) }}</span>
              <Medal v-if="r.rank <= 3" class="absolute -right-1 -bottom-1 size-6 drop-shadow" :class="r.rank === 1 ? 'text-amber-ink' : r.rank === 2 ? 'text-muted' : 'text-coral-ink'" aria-hidden="true" />
            </div>
            <p class="mt-2 line-clamp-2 text-small font-semibold sm:text-body">{{ r.name }}</p>
            <p class="truncate text-caption text-muted">{{ r.district }}</p>
            <div class="podium-step mt-3 flex w-full flex-col items-center justify-start rounded-t-3xl pt-3" :style="{ '--d': `${r.rank === 1 ? 300 : r.rank === 2 ? 140 : 220}ms` }" :class="[step(r.rank), r.rank === 1 ? 'bg-primary text-on-primary' : 'bg-surface shadow-soft']">
              <span class="text-h2 font-bold tabular sm:text-display">{{ r.rank }}</span>
              <span class="text-caption font-semibold" :class="r.rank === 1 ? 'text-white/85' : 'text-muted'">{{ t('rating.days', { n: r.days }) }}</span>
            </div>
          </li>
        </ol>

        <!-- таблица -->
        <section class="relative -mt-px rounded-card bg-surface p-3 shadow-soft sm:p-5">
          <ul class="stagger divide-y divide-line">
            <li v-for="r in data.rows" :key="r.volunteer_id" class="row-hover flex items-center gap-3 rounded-2xl px-2 py-3">
              <span class="w-7 shrink-0 text-center text-body font-bold tabular" :class="r.rank <= 3 ? 'text-primary' : 'text-muted'">{{ r.rank }}</span>
              <span class="grid size-11 shrink-0 place-items-center rounded-2xl bg-indigo-soft text-small font-bold text-primary">{{ initials(r.name) }}</span>
              <span class="min-w-0 flex-1">
                <span class="block truncate font-semibold">{{ r.name }}</span>
                <span class="block truncate text-caption text-muted">{{ [r.district, r.clinic_name].filter(Boolean).join(' · ') }}</span>
              </span>
              <span v-if="r.certificates" class="hidden items-center gap-1 rounded-full bg-lime px-2.5 py-1 text-caption font-semibold text-lime-ink sm:inline-flex"><Award class="size-3.5" aria-hidden="true" /> {{ r.certificates }}</span>
              <span class="shrink-0 rounded-full px-2.5 py-1 text-caption font-semibold" :class="tone[r.level]">{{ t(`rating.level.${r.level}`) }}</span>
              <span class="w-16 shrink-0 text-right">
                <span v-count="r.days" class="block text-body font-bold tabular">{{ r.days }}</span>
                <span class="block text-caption text-muted">{{ t('rating.days_short') }}</span>
              </span>
            </li>
          </ul>
        </section>
        <p class="mt-4 text-center text-caption text-muted">{{ t('rating.how') }}</p>
      </template>

      <RouterLink to="/pro/volunteer/signup" class="press lift mx-auto mt-8 flex max-w-md items-center gap-3 rounded-card bg-lime p-5 text-ink">
        <HandHeart class="size-6 shrink-0 text-lime-ink" aria-hidden="true" />
        <span class="min-w-0">
          <span class="block font-semibold">{{ t('pro.be_volunteer') }}</span>
          <span class="block text-small text-muted">{{ t('pro.be_volunteer_sub') }}</span>
        </span>
      </RouterLink>
    </div>
  </div>
</template>
