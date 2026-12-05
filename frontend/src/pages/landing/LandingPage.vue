<script setup lang="ts">
// 5. Лендинг для жюри. Mobile First, от 1024 px две колонки. Основной язык русский, переключатель «Қаз · Рус».
import { RouterLink } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ArrowRight, Check, Send, Stethoscope, Trophy } from 'lucide-vue-next'
import { i18n } from '../../i18n'
import { openTelegramBot } from '../../composables/useTelegram'
import LangSwitch from '../../components/auth/LangSwitch.vue'
import PhoneMockup from '../../components/landing/PhoneMockup.vue'
import AgentsDiagram from '../../components/landing/AgentsDiagram.vue'

// без явного выбора лендинг открывается по-русски, а браузеру на английском или турецком — на его языке
if (!localStorage.getItem('umutpa.lang')) {
  const nav = (navigator.language || '').slice(0, 2).toLowerCase()
  const lang = nav === 'en' || nav === 'tr' ? nav : 'ru'
  i18n.global.locale.value = lang
  document.documentElement.lang = lang
}

const { t } = useI18n()
const DEMO = '7K2Q9M'
// демо-семья «Сәуле апа» есть и на живом сайте: кнопка сразу подставляет её код
const demoTo = { path: '/login', query: { code: DEMO } }

const steps = [
  { n: 1, icon: 'speech' },
  { n: 2, icon: 'phone' },
  { n: 3, icon: 'bell' },
]
const diffs = [
  { n: 1, icon: 'pill' },
  { n: 2, icon: 'phone' },
  { n: 3, icon: 'heart' },
]
const langs = [
  { v: 'kk', label: 'Қазақша' }, { v: 'ru', label: 'Русский' }, { v: 'tr', label: 'Türkçe' }, { v: 'en', label: 'English' },
]
const team = [
  { role: 'landing.role_server', icon: 'robot' },
  { role: 'landing.role_ui', icon: 'sparkles' },
  { role: 'landing.role_ai', icon: 'speech' },
]
</script>

<template>
  <div class="relative min-h-dvh overflow-x-hidden bg-canvas text-ink">
    <div class="blob-bg pointer-events-none absolute inset-x-0 top-0 h-[720px] opacity-80" aria-hidden="true" />

    <header class="safe-t relative mx-auto flex max-w-[1120px] items-center justify-between gap-3 px-5 pt-4 lg:px-8">
      <span class="flex items-center gap-2 text-h3">
        <img src="/app-icon-192.png" alt="" width="36" height="36" class="size-9 rounded-xl" /> Umutpa
      </span>
      <div class="flex items-center gap-2">
        <LangSwitch compact />
<RouterLink to="/pro/login" class="press inline-flex size-12 items-center justify-center gap-2 rounded-full border-[1.5px] border-line bg-surface text-small font-semibold hover:bg-surface-2 sm:w-auto sm:px-4" :aria-label="t('pro.staff_enter')" data-testid="staff-login">
          <Stethoscope class="size-5" aria-hidden="true" /><span class="hidden sm:inline">{{ t('pro.staff_enter') }}</span>
        </RouterLink>
                <RouterLink to="/login" class="press hidden h-12 items-center rounded-full px-4 text-small font-semibold sm:inline-flex hover:bg-surface-2">{{ t('login.enter') }}</RouterLink>
      </div>
    </header>

    <main class="relative">
      <!-- 1. первый экран -->
      <section class="mx-auto grid max-w-[1120px] gap-10 px-5 pt-10 pb-16 lg:grid-cols-[1.1fr_1fr] lg:items-center lg:px-8 lg:pt-16 lg:pb-24">
        <div>
          <p class="inline-flex rounded-full bg-surface/70 px-4 py-2 text-small font-semibold backdrop-blur">{{ t('landing.eyebrow') }}</p>
          <h1 class="mt-5 text-[2.75rem] leading-[1.02] font-bold tracking-[-0.035em] sm:text-[3.5rem] lg:text-[4rem]">{{ t('landing.hero_a') }}<em class="font-bold italic">{{ t('landing.hero_em') }}</em>{{ t('landing.hero_b') }}</h1>
          <p class="mt-5 max-w-xl text-body text-muted">{{ t('landing.hero_sub') }}</p>
          <div class="mt-8 flex flex-col gap-3 sm:flex-row">
            <button type="button" class="press inline-flex min-h-14 items-center justify-center gap-2 rounded-full bg-primary px-6 font-semibold text-on-primary" @click="openTelegramBot()">
              <Send class="size-5" /> {{ t('action.open_tg') }}
            </button>
            <RouterLink :to="demoTo" class="press inline-flex min-h-14 items-center justify-center gap-2 rounded-full border-[1.5px] border-line bg-surface px-6 font-semibold">
              {{ t('landing.demo') }} <ArrowRight class="size-5" />
            </RouterLink>
          </div>
          <p class="mt-3 text-caption text-muted">{{ t('more.demo_hint', { code: DEMO }) }}</p>
          <RouterLink to="/pro/login" class="press mt-6 flex items-center gap-3 rounded-card bg-surface/80 p-4 backdrop-blur hover:bg-surface">
            <span class="grid size-11 shrink-0 place-items-center rounded-full bg-lime text-ink"><Stethoscope class="size-5" aria-hidden="true" /></span>
            <span class="min-w-0 flex-1">
              <span class="block font-semibold">{{ t('pro.staff_enter') }}</span>
              <span class="block text-small text-muted">{{ t('pro.staff_enter_hint') }}</span>
            </span>
            <ArrowRight class="size-5 shrink-0" aria-hidden="true" />
          </RouterLink>
        </div>
        <PhoneMockup />
      </section>

      <!-- 2. проблема -->
      <!-- TODO перед защитой: сверить цифры с актуальным бюллетенем ВОЗ (Dementia fact sheet); вставить цифру по Казахстану с источником. -->
      <section class="mx-auto max-w-[1120px] px-5 py-12 lg:px-8">
        <div class="rounded-sheet bg-primary p-6 text-on-primary sm:p-10">
          <h2 class="max-w-2xl text-h1">{{ t('landing.problem_title') }}</h2>
          <div class="mt-8 grid gap-6 sm:grid-cols-3">
            <div>
              <p class="tabular text-[3rem] leading-none font-bold tracking-tight text-white">{{ t('landing.stat1_n') }}</p>
              <p class="mt-2 text-body opacity-80">{{ t('landing.stat1') }}</p>
            </div>
            <div>
              <p class="tabular text-[3rem] leading-none font-bold tracking-tight text-white">{{ t('landing.stat2_n') }}</p>
              <p class="mt-2 text-body opacity-80">{{ t('landing.stat2') }}</p>
            </div>
            <div class="rounded-tile border border-dashed border-current/40 p-4">
              <p class="text-[3rem] leading-none font-bold tracking-tight opacity-60">—</p>
              <p class="mt-2 text-small opacity-80">{{ t('landing.stat_kz') }}</p>
            </div>
          </div>
          <p class="mt-6 text-caption opacity-70">{{ t('landing.stat_source') }}</p>
        </div>
      </section>

      <!-- 3. как работает -->
      <section class="mx-auto max-w-[1120px] px-5 py-12 lg:px-8">
        <h2 class="text-display">{{ t('landing.how_title') }}</h2>
        <ol class="mt-8 grid gap-3 md:grid-cols-3">
          <li v-for="s in steps" :key="s.n" class="rounded-card bg-surface p-6">
            <div class="flex items-center justify-between">
              <img :src="`/icons/${s.icon}.webp`" alt="" width="64" height="64" class="size-16" loading="lazy" />
              <span class="tabular grid size-10 place-items-center rounded-full bg-lime text-body font-bold text-ink">{{ s.n }}</span>
            </div>
            <h3 class="mt-5 text-h3">{{ t(`landing.step${s.n}_t`) }}</h3>
            <p class="mt-2 text-body text-muted">{{ t(`landing.step${s.n}_d`) }}</p>
          </li>
        </ol>
      </section>

      <!-- 4. чем отличаемся -->
      <section class="mx-auto max-w-[1120px] px-5 py-12 lg:px-8">
        <h2 class="text-display">{{ t('landing.diff_title') }}</h2>
        <div class="mt-8 grid gap-3 md:grid-cols-3">
          <article v-for="d in diffs" :key="d.n" class="rounded-card p-6" :class="d.n === 1 ? 'bg-primary text-on-primary' : 'bg-surface'">
            <img :src="`/icons/${d.icon}.webp`" alt="" width="56" height="56" class="size-14" loading="lazy" />
            <h3 class="mt-5 text-h3">{{ t(`landing.diff${d.n}_t`) }}</h3>
            <p class="mt-2 text-body" :class="d.n === 1 ? 'opacity-80' : 'text-muted'">{{ t(`landing.diff${d.n}_d`) }}</p>
          </article>
        </div>
      </section>

      <!-- 5. где здесь ИИ -->
      <section class="mx-auto grid max-w-[1120px] gap-8 px-5 py-12 lg:grid-cols-[1fr_1.4fr] lg:px-8">
        <div>
          <h2 class="text-display">{{ t('landing.ai_title') }}</h2>
          <p class="mt-4 text-body text-muted">{{ t('landing.ai_sub') }}</p>
        </div>
        <AgentsDiagram />
      </section>

      <!-- 6. безопасность и 7. языки -->
      <section class="mx-auto grid max-w-[1120px] gap-3 px-5 py-12 lg:grid-cols-2 lg:px-8">
        <div class="rounded-card bg-surface p-6">
          <img src="/icons/shield.webp" alt="" width="56" height="56" class="size-14" loading="lazy" />
          <h2 class="mt-4 text-h2">{{ t('landing.safety_title') }}</h2>
          <ul class="mt-4 space-y-3">
            <li v-for="n in 4" :key="n" class="flex items-start gap-3 text-body">
              <span class="grid size-7 shrink-0 place-items-center rounded-full bg-lime text-ink"><Check class="size-4" :stroke-width="3" aria-hidden="true" /></span>
              {{ t(`landing.safe${n}`) }}
            </li>
          </ul>
        </div>
        <div class="rounded-card bg-indigo-soft p-6">
          <img src="/icons/speech.webp" alt="" width="56" height="56" class="size-14" loading="lazy" />
          <h2 class="mt-4 text-h2">{{ t('landing.langs_title') }}</h2>
          <div class="mt-4 flex flex-wrap gap-2">
            <span v-for="l in langs" :key="l.v" :lang="l.v" class="inline-flex h-10 items-center rounded-full bg-surface px-4 text-small font-semibold">{{ l.label }}</span>
          </div>
          <p class="mt-5 text-h3">{{ t('landing.langs_text') }}</p>
        </div>
      </section>

      <!-- 8. финал -->
      <section class="mx-auto max-w-[1120px] px-5 pt-12 pb-16 lg:px-8">
        <div class="relative overflow-hidden rounded-sheet bg-surface p-6 sm:p-10">
          <div class="blob-bg pointer-events-none absolute inset-0 opacity-50" aria-hidden="true" />
          <div class="relative">
            <h2 class="text-h1">{{ t('landing.final_title') }}</h2>
            <p class="mt-3 max-w-xl text-body text-muted">{{ t('landing.final_text', { code: DEMO }) }}</p>
            <div class="mt-6 flex flex-col gap-3 sm:flex-row">
              <button type="button" class="press inline-flex min-h-14 items-center justify-center gap-2 rounded-full bg-primary px-6 font-semibold text-on-primary" @click="openTelegramBot()">
                <Send class="size-5" /> {{ t('action.open_tg') }}
              </button>
              <RouterLink :to="demoTo" class="press inline-flex min-h-14 items-center justify-center gap-2 rounded-full border-[1.5px] border-line bg-surface px-6 font-semibold">
                {{ t('landing.demo') }} <ArrowRight class="size-5" />
              </RouterLink>
              <RouterLink to="/rating" class="press inline-flex min-h-14 items-center justify-center gap-2 rounded-full bg-lime px-6 font-semibold text-ink">
                <Trophy class="size-5" aria-hidden="true" /> {{ t('rating.link') }}
              </RouterLink>
            </div>
          </div>
        </div>

        <h2 class="mt-14 text-h2">{{ t('landing.team') }}</h2>
        <!-- TODO: фото и имена участников команды -->
        <ul class="mt-5 grid gap-3 sm:grid-cols-3">
          <li v-for="m in team" :key="m.role" class="flex items-center gap-4 rounded-card bg-surface p-4">
            <span class="grid size-16 shrink-0 place-items-center rounded-full bg-surface-2"><img :src="`/icons/${m.icon}.webp`" alt="" width="36" height="36" class="size-9" loading="lazy" /></span>
            <div class="min-w-0">
              <p class="text-body font-semibold">{{ t('landing.member') }}</p>
              <p class="text-small text-muted">{{ t(m.role) }}</p>
            </div>
          </li>
        </ul>
        <p class="mt-12 text-caption text-muted">Umutpa · 2026 · 3D-иконки: Microsoft Fluent Emoji (MIT)</p>
      </section>
    </main>
  </div>
</template>
