<script setup lang="ts">
// Кабинет родственника. До 1023 px — плавающее белое нижнее меню (пилюля 64 px) с кнопкой «+» в центре.
// От 1024 px — композиция «как в соцсети»: верхняя панель; слева карточка близкого со статистикой и меню;
// в центре сверху полоса близких, под ней страница; от 1280 px справа — родственники и ближайшие дела.
// В Telegram, когда видна MainButton, нижнее меню скрыто.
import { computed, ref, watch } from 'vue'
import { useRoute, RouterLink, RouterView, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { useMediaQuery } from '@vueuse/core'
import { House, CalendarDays, Users, MapPin, ChartPie, Plus, Settings, Bell, ChevronRight, Send, Stethoscope, HandHeart } from 'lucide-vue-next'
import { haptic, useBackButton } from '../composables/useTelegram'
import { usePolling } from '../composables/usePolling'
import { useFormat } from '../composables/useFormat'
import OfflineBar from '../components/ui/OfflineBar.vue'
import TaskIcon from '../components/ui/TaskIcon.vue'
import PhoneStatusPill from '../components/app/PhoneStatusPill.vue'
import PeopleStrip from '../components/app/PeopleStrip.vue'
import { api, MOCK } from '../api'
import type { Card, Today } from '../api/types'
import { useSession } from '../stores/session'

const { t, te } = useI18n()
const f = useFormat()
const route = useRoute()
const router = useRouter()
const session = useSession()

const tabs = [
  { to: '/app', key: 'nav.today', icon: House, exact: true },
  { to: '/app/schedule', key: 'nav.schedule', icon: CalendarDays },
  { to: '/app/people', key: 'nav.people', icon: Users },
  { to: '/app/map', key: 'map.title', icon: MapPin },
  { to: '/app/report', key: 'nav.report', icon: ChartPie },
]
// Разделы от врача и волонтёров
const extraTabs = [
  { to: '/app/care', key: 'care.nav', icon: Stethoscope },
  { to: '/app/volunteers', key: 'vol.nav', icon: HandHeart },
]
const isActive = (tab: { to: string; exact?: boolean }) => (tab.exact ? route.path === tab.to : route.path.startsWith(tab.to))
// Вложенные экраны: свой заголовок и BackButton Telegram вместо меню
const nested = computed(() => route.meta.nested === true)
useBackButton(() => { if (nested.value) router.back() })

// ---------- данные для боковых колонок (только на компьютере)
const desk = useMediaQuery('(min-width: 1024px)')
const family = computed(() => session.family)
const today = ref<Today | null>(null)
const cards = ref<Card[] | null>(null)

async function loadToday() {
  if (!desk.value) return
  today.value = await api.today()
}
async function loadCards() {
  if (!desk.value) return
  cards.value = await api.cards()
}
usePolling(loadToday, 30_000)
// карточки меняются только из кабинета — обновляем при переходах
watch([() => route.path, desk], () => { loadCards().catch(() => {}); loadToday().catch(() => {}) }, { immediate: true })

const now = ref(new Date())
usePolling(() => (now.value = new Date()), 60_000, false)
const greeting = computed(() => (family.value ? f.greeting(now.value, family.value.tz) : ''))
const dateLine = computed(() => (family.value ? f.dateLine(now.value, family.value.tz) : ''))

const items = computed(() => today.value?.items ?? [])
const doneCount = computed(() => items.value.filter((i) => i.event?.status === 'done').length)
const missedCount = computed(() => today.value?.missed.length ?? 0)
const upcoming = computed(() =>
  items.value
    .filter((i) => !i.event || ['pending', 'reminded', 'snoozed'].includes(i.event.status))
    .filter((i) => new Date(i.scheduled_at).getTime() >= now.value.getTime() - 30 * 60_000)
    .slice(0, 5),
)
const relatives = computed(() => [...(family.value?.relatives ?? [])].sort((a, b) => a.notify_order - b.notify_order))
const rel = (r: string) => (te(`relation.${r}`) ? t(`relation.${r}`) : te(`link.roles.${r}`) ? t(`link.roles.${r}`) : r)
// Полоса близких сверху — на всех основных экранах, кроме самого раздела «Близкие»
const showStrip = computed(() => !nested.value && route.path !== '/app/people')

const avatarTones = ['bg-indigo-soft text-primary', 'bg-lime text-lime-ink', 'bg-amber text-amber-ink', 'bg-coral text-coral-ink']
</script>

<template>
  <div class="app-h bg-canvas">
    <OfflineBar />

    <!-- верхняя панель, lg -->
    <header class="sticky top-0 z-30 hidden border-b border-line/70 bg-surface/85 backdrop-blur-xl lg:block">
      <div class="mx-auto flex h-[72px] max-w-[1440px] items-center gap-6 px-6">
        <RouterLink to="/app" class="flex w-[264px] shrink-0 items-center gap-2.5 text-h2 font-bold">
          <img src="/app-icon-192.png" alt="" class="size-9 rounded-xl" /> Umutpa
        </RouterLink>
        <div class="min-w-0 flex-1">
          <p v-if="family" class="truncate text-h3"><span class="font-normal text-muted">{{ greeting }},</span> {{ family.me.name }}</p>
          <p class="truncate text-caption text-muted first-letter:uppercase">{{ dateLine }}</p>
        </div>
        <RouterLink to="/app/add" class="press btn btn-primary group inline-flex h-11 shrink-0 items-center gap-2 rounded-full bg-primary px-5 text-small font-semibold text-on-primary shadow-[0_6px_16px_-6px_rgb(91_95_239/0.6)]">
          <Plus class="size-5 transition-transform duration-300 ease-soft group-hover:rotate-90" :stroke-width="2.25" aria-hidden="true" /> {{ t('nav.add') }}
        </RouterLink>
        <RouterLink to="/app" class="press relative grid size-11 shrink-0 place-items-center rounded-full bg-canvas text-ink transition-colors hover:bg-surface-2" :aria-label="missedCount ? `${t('desk.missed_badge')}: ${missedCount}` : t('nav.today')" :title="t('desk.missed_badge')">
          <Bell class="size-5" :stroke-width="1.75" aria-hidden="true" />
          <span v-if="missedCount" class="mx-pop absolute top-2 right-2.5 size-2.5 rounded-full bg-coral-strong ring-2 ring-surface" />
        </RouterLink>
        <RouterLink v-if="family" to="/app/family" class="press group flex shrink-0 items-center gap-2.5 rounded-full py-1 pr-3 pl-1 transition-colors hover:bg-surface-2">
          <span class="grid size-10 place-items-center rounded-full bg-indigo-soft text-h3 font-bold text-primary">{{ family.me.name.charAt(0) }}</span>
          <span class="max-w-36 truncate text-small font-semibold">{{ family.me.name }}</span>
          <Settings class="size-4 text-muted transition-transform duration-500 ease-soft group-hover:rotate-45" aria-hidden="true" />
        </RouterLink>
      </div>
    </header>

    <div class="lg:mx-auto lg:grid lg:max-w-[1440px] lg:grid-cols-[264px_minmax(0,1fr)] lg:gap-6 lg:px-6 lg:pt-6 xl:grid-cols-[264px_minmax(0,1fr)_304px]">
      <!-- левая колонка, lg -->
      <aside class="no-scrollbar sticky top-[96px] hidden max-h-[calc(100dvh-96px)] flex-col gap-4 self-start overflow-y-auto pb-6 lg:flex">
        <!-- карточка близкого, как профиль в референсе -->
        <section v-if="family" class="mx-rise rounded-card bg-surface p-4 shadow-soft">
          <div class="flex items-center gap-3">
            <img v-if="family.elder_photo_url" :src="family.elder_photo_url" alt="" class="size-12 shrink-0 rounded-2xl object-cover" />
            <span v-else class="grid size-12 shrink-0 place-items-center rounded-2xl bg-indigo-soft text-h2 font-bold text-primary">{{ family.elder_name.charAt(0) }}</span>
            <div class="min-w-0">
              <p class="truncate text-h3">{{ family.elder_name }}</p>
              <p class="truncate text-caption text-muted">{{ t('family.elder') }}</p>
            </div>
          </div>
          <div class="mt-3"><PhoneStatusPill :family="family" light /></div>
          <div class="mt-4 grid grid-cols-3 gap-2 border-t border-line pt-4 text-center">
            <div>
              <p class="text-h3 tabular">{{ today ? `${doneCount}/${items.length}` : '—' }}</p>
              <p class="mt-0.5 text-[0.75rem] leading-4 text-muted">{{ t('desk.stat_done') }}</p>
            </div>
            <div>
              <p class="text-h3 tabular">{{ today ? `${today.days_without_misses}/7` : '—' }}</p>
              <p class="mt-0.5 text-[0.75rem] leading-4 text-muted">{{ t('desk.stat_clean') }}</p>
            </div>
            <div>
              <p class="text-h3 tabular" :class="today?.missed_week ? 'text-coral-ink' : ''">{{ today ? today.missed_week : '—' }}</p>
              <p class="mt-0.5 text-[0.75rem] leading-4 text-muted">{{ t('desk.stat_missed') }}</p>
            </div>
          </div>
        </section>

        <!-- меню -->
        <nav class="relative rounded-card bg-surface p-3 shadow-soft" :aria-label="t('nav.today')">
          <!-- индикатор активного пункта плавно переезжает между строками -->
          <span
            class="nav-ind pointer-events-none absolute inset-x-3 top-3 h-12 rounded-2xl bg-primary shadow-[0_8px_20px_-10px_rgb(91_95_239/0.8)]"
            :class="tabs.findIndex(isActive) < 0 ? 'opacity-0' : ''"
            :style="{ transform: `translateY(${Math.max(0, tabs.findIndex(isActive)) * 48}px)` }"
            aria-hidden="true"
          />
          <RouterLink
            v-for="tab in tabs" :key="tab.to" :to="tab.to"
            class="press relative flex h-12 items-center gap-3 rounded-2xl px-4 font-medium transition-colors duration-300 ease-soft"
            :class="isActive(tab) ? 'text-on-primary' : 'text-muted hover:bg-surface-2 hover:text-ink'"
            :aria-current="isActive(tab) ? 'page' : undefined"
          >
            <component :is="tab.icon" class="size-5 shrink-0" :stroke-width="isActive(tab) ? 2.25 : 1.75" />
            <span class="flex-1 truncate">{{ t(tab.key) }}</span>
            <span v-if="tab.to === '/app' && missedCount" class="grid h-6 min-w-6 place-items-center rounded-full px-1.5 text-caption font-semibold tabular" :class="isActive(tab) ? 'bg-white/25 text-white' : 'bg-coral-strong text-white'">{{ missedCount }}</span>
            <span v-else-if="tab.to === '/app/people' && cards?.length" class="grid h-6 min-w-6 place-items-center rounded-full px-1.5 text-caption font-semibold tabular" :class="isActive(tab) ? 'bg-white/25 text-white' : 'bg-indigo-soft text-primary'">{{ cards.length }}</span>
          </RouterLink>

          <div class="mx-1 my-3 border-t border-line" />
          <RouterLink
            v-for="x in extraTabs" :key="x.to" :to="x.to"
            class="press flex h-12 items-center gap-3 rounded-2xl px-4 font-medium transition-colors duration-200 ease-soft"
            :class="isActive({ to: x.to }) ? 'nav-pill bg-primary text-on-primary' : 'text-muted hover:bg-surface-2 hover:text-ink'"
          >
            <component :is="x.icon" class="size-5 shrink-0" /> {{ t(x.key) }}
          </RouterLink>
          <RouterLink
            to="/app/family" class="press flex h-12 items-center gap-3 rounded-2xl px-4 font-medium transition-colors duration-200 ease-soft"
            :class="isActive({ to: '/app/family' }) ? 'nav-pill bg-primary text-on-primary' : 'text-muted hover:bg-surface-2 hover:text-ink'"
          >
            <Settings class="size-5 shrink-0" /> {{ t('nav.family') }}
          </RouterLink>
        </nav>

        <footer class="px-2 text-caption text-faint">
          <p>{{ t('desk.footer') }}</p>
          <p v-if="MOCK" class="mt-1">Демо без сервера</p>
        </footer>
      </aside>

      <!-- центр -->
      <main class="mx-auto w-full max-w-[1120px] pb-36 lg:mx-0 lg:max-w-none lg:min-w-0 lg:pb-12">
        <PeopleStrip v-if="showStrip" :cards="cards" class="mb-6 hidden lg:block" />
        <RouterView v-slot="{ Component }">
          <div :key="route.path" class="page-in"><component :is="Component" /></div>
        </RouterView>
      </main>

      <!-- правая колонка, xl -->
      <aside class="no-scrollbar sticky top-[96px] hidden max-h-[calc(100dvh-96px)] flex-col gap-4 self-start overflow-y-auto pb-6 xl:flex">
        <!-- родственники: кто получает оповещения, как «Messages» в референсе -->
        <section v-if="family" class="mx-rise rounded-card bg-surface p-4 shadow-soft [--d:80ms]">
          <div class="mb-3 flex items-center justify-between gap-2">
            <h2 class="text-h3">{{ t('family.relatives') }}</h2>
            <RouterLink to="/app/family" class="press grid size-9 place-items-center rounded-full text-muted hover:bg-surface-2" :aria-label="t('nav.family')">
              <Settings class="size-[18px]" aria-hidden="true" />
            </RouterLink>
          </div>
          <p class="mb-2 text-caption text-muted">{{ t('family.order') }}</p>
          <ul class="space-y-1">
            <li v-for="(r, idx) in relatives" :key="r.id" class="row-hover flex items-center gap-3 rounded-2xl px-1 py-1.5">
              <span class="relative shrink-0">
                <span class="grid size-10 place-items-center rounded-full text-small font-bold" :class="avatarTones[idx % avatarTones.length]">{{ r.name.charAt(0) }}</span>
                <span
                  class="absolute -right-0.5 -bottom-0.5 size-3 rounded-full ring-2 ring-surface"
                  :class="r.telegram_linked ? 'bg-emerald-500' : 'bg-faint'"
                  :title="r.telegram_linked ? t('family.tg_on') : t('desk.tg_off')"
                />
              </span>
              <span class="min-w-0 flex-1">
                <span class="block truncate text-small font-semibold">{{ r.name }}<span v-if="r.id === family.me.id" class="font-normal text-muted"> · {{ t('desk.you') }}</span></span>
                <span class="flex items-center gap-1 truncate text-caption text-muted">
                  {{ rel(r.relation) }}
                  <Send v-if="r.telegram_linked" class="size-3 text-[#2AABEE]" aria-hidden="true" />
                </span>
              </span>
              <span class="grid size-6 shrink-0 place-items-center rounded-full bg-canvas text-caption font-semibold text-muted tabular">{{ idx + 1 }}</span>
            </li>
          </ul>
          <RouterLink to="/app/family" class="mt-2 inline-flex items-center gap-1 px-1 text-small font-semibold group text-primary hover:underline">
            {{ t('desk.view_all') }} <ChevronRight class="chev-nudge size-4" aria-hidden="true" />
          </RouterLink>
        </section>

        <!-- ближайшие дела сегодня, как «Events» -->
        <section class="mx-rise rounded-card bg-surface p-4 shadow-soft [--d:160ms]">
          <div class="mb-3 flex items-center justify-between gap-2">
            <h2 class="text-h3">{{ t('desk.upcoming') }}</h2>
            <span v-if="today" class="rounded-full bg-indigo-soft px-2.5 py-1 text-caption font-semibold text-primary tabular">{{ doneCount }}/{{ items.length }}</span>
          </div>
          <div v-if="!today" class="space-y-2" aria-hidden="true">
            <div v-for="i in 3" :key="i" class="h-12 skeleton rounded-2xl" />
          </div>
          <p v-else-if="!upcoming.length" class="flex items-center gap-3 rounded-2xl bg-canvas p-3 text-small text-muted">
            <TaskIcon icon="check" :size="32" class="size-8" /> {{ t('desk.all_done') }}
          </p>
          <ul v-else class="stagger space-y-1">
            <li v-for="i in upcoming" :key="`${i.task.id}-${i.scheduled_at}`">
              <RouterLink :to="`/app/tasks/${i.task.id}`" class="press flex items-center gap-3 rounded-2xl p-1.5 transition-colors hover:bg-canvas">
                <span class="grid size-10 shrink-0 place-items-center rounded-xl bg-canvas"><TaskIcon :icon="i.task.icon" :size="28" class="size-7" /></span>
                <span class="min-w-0 flex-1">
                  <span class="block truncate text-small font-semibold">{{ i.task.title }}</span>
                  <span v-if="i.task.hint" class="block truncate text-caption text-muted">{{ i.task.hint }}</span>
                </span>
                <span class="shrink-0 text-small font-semibold tabular">{{ f.hhmm(i.scheduled_at, family?.tz ?? 'UTC') }}</span>
              </RouterLink>
            </li>
          </ul>
          <RouterLink to="/app/schedule" class="mt-2 inline-flex items-center gap-1 px-1 text-small font-semibold group text-primary hover:underline">
            {{ t('nav.schedule') }} <ChevronRight class="chev-nudge size-4" aria-hidden="true" />
          </RouterLink>
        </section>
      </aside>
    </div>

    <!-- нижнее меню, до lg: белая пилюля, активная вкладка — мягкая индиго-пилюля с подписью, «+» в центре -->
    <nav v-if="!nested" class="nav-bar safe-b pointer-events-none fixed inset-x-0 bottom-0 z-30 flex justify-center px-3 pb-3 lg:hidden" :aria-label="t('nav.today')">
      <div class="pointer-events-auto flex h-16 w-full max-w-md items-center justify-between rounded-full bg-surface/95 px-2 shadow-float ring-1 ring-line/60 backdrop-blur-xl">
        <template v-for="(tab, idx) in tabs" :key="tab.to">
          <RouterLink
            v-if="idx === 2"
            to="/app/add"
            class="press fab-glow grid size-11 shrink-0 place-items-center rounded-full bg-primary text-on-primary shadow-[0_6px_16px_-6px_rgb(91_95_239/0.6)]"
            :aria-label="t('nav.add')"
          >
            <Plus class="size-6" :stroke-width="2.25" />
          </RouterLink>
          <RouterLink
            :to="tab.to"
            class="press flex h-12 items-center justify-center gap-2 rounded-full transition-[background-color,padding,color] duration-300 ease-soft"
            :class="isActive(tab) ? 'bg-indigo-soft px-3.5 text-primary' : 'w-12 text-faint'"
            :aria-label="t(tab.key)" :aria-current="isActive(tab) ? 'page' : undefined"
            @click="haptic.select()"
          >
            <component :is="tab.icon" class="size-6 shrink-0" :stroke-width="isActive(tab) ? 2.25 : 1.75" />
            <span v-if="isActive(tab)" class="nav-label hidden text-small font-semibold min-[360px]:inline-block">{{ t(tab.key) }}</span>
          </RouterLink>
        </template>
      </div>
    </nav>
  </div>
</template>

<style scoped>
/* MainButton Telegram видна — нашего меню нет, чтобы не было двух панелей */
:global(html.tg-main-button) .nav-bar { display: none; }
</style>
