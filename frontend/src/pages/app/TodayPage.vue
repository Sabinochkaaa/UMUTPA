<script setup lang="ts">
// Сегодня (/app): индиго-шапка с телефоном на связи и приветствием, лист с пропуском,
// чипами, карточкой «Келесі», планом дня и плитками недели. Тихое обновление раз в 15 с.
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { RouterLink, useRouter } from 'vue-router'
import { Settings, TriangleAlert, Plus, RotateCw, BellRing, Camera, PenLine, Sparkles, Video, MapPin, ChevronRight } from 'lucide-vue-next'
import { api } from '../../api'
import type { Card, Geo, TaskType, Today } from '../../api/types'
import { useMyCircle } from '../../composables/useMyCircle'
import { useSession } from '../../stores/session'
import { useFormat } from '../../composables/useFormat'
import { usePolling } from '../../composables/usePolling'
import { haptic } from '../../composables/useTelegram'
import Chip from '../../components/ui/Chip.vue'
import Skeleton from '../../components/ui/Skeleton.vue'
import TaskIcon from '../../components/ui/TaskIcon.vue'
import Button from '../../components/ui/Button.vue'
import PhoneStatusPill from '../../components/app/PhoneStatusPill.vue'
import TaskRow from '../../components/app/TaskRow.vue'
import Toast from '../../components/app/Toast.vue'
import { useToast } from '../../components/app/useToast'

const { t } = useI18n()
const f = useFormat()
const session = useSession()
const toast = useToast()
const router = useRouter()

// Композер на компьютере (как «What's on your mind?»): текст уходит агенту через экран «Добавить»
const draft = ref('')
const tpl = ['core.tpl_med', 'core.tpl_doctor', 'core.tpl_walk'] as const
const tplLabel = { 'core.tpl_med': 'add.chips.daily_med', 'core.tpl_doctor': 'add.chips.doctor', 'core.tpl_walk': 'add.chips.walk' } as const
function insertTpl(key: (typeof tpl)[number]) {
  const cur = draft.value.trimEnd()
  draft.value = cur ? `${cur.replace(/[.,;]?$/, '.')} ${t(key)}` : t(key)
}
function compose() {
  const text = draft.value.trim()
  router.push(text ? { path: '/app/add', query: { text, go: '1' } } : '/app/add')
}

const family = computed(() => session.family!)
const tz = computed(() => family.value.tz)
const data = ref<Today | null>(null)
const failed = ref(false)
const busy = ref<string | null>(null)

async function load() {
  try {
    const [today, fam] = await Promise.all([api.today(), api.family()])
    data.value = today
    session.family = fam
    failed.value = false
  } catch (e) {
    if (!data.value) failed.value = true
    throw e
  }
}
const { run: reload } = usePolling(load, 15_000)

const now = ref(new Date())
usePolling(() => (now.value = new Date()), 30_000, false)
const greeting = computed(() => f.greeting(now.value, tz.value))

const items = computed(() => data.value?.items ?? [])
const doneCount = computed(() => items.value.filter((i) => i.event?.status === 'done').length)

type Filter = 'all' | TaskType
const filter = ref<Filter>('all')
const filters: Filter[] = ['all', 'med', 'meeting', 'task']
const match = (type: TaskType) => filter.value === 'all' || filter.value === type
const shown = computed(() => items.value.filter((i) => match(i.task.type)))
const next = computed(() => (data.value?.next && match(data.value.next.task.type) ? data.value.next : null))
const missed = computed(() => data.value?.missed[0] ?? null)

// «6 / 7 · өткізусіз күн» → число крупно, подпись под ним
function tile(key: string, n: number) {
  const s = t(key, { n })
  const i = s.indexOf(' · ')
  return i < 0 ? { num: String(n), label: s } : { num: s.slice(0, i), label: s.slice(i + 3) }
}
const tileClean = computed(() => tile('today.tile_clean', data.value?.days_without_misses ?? 0))
const tileMissed = computed(() => tile('today.tile_missed', data.value?.missed_week ?? 0))

async function onMissed(action: 'ill_call' | 'done') {
  if (!missed.value) return
  busy.value = action
  try {
    await api.patchEvent(missed.value.id, action)
    haptic.success()
    toast.show(t('common.saved'))
    await reload()
  } catch {
    haptic.error()
    toast.show(t('error.save'))
  } finally {
    busy.value = null
  }
}

async function remindNow() {
  if (!next.value) return
  busy.value = 'remind'
  try {
    await api.remindNow(next.value.task.id)
    haptic.success()
    toast.show(t('core.remind_sent'))
    await reload()
  } catch {
    haptic.error()
    toast.show(t('error.save'))
  } finally {
    busy.value = null
  }
}

// «Ваш кружок»: пока своего кружка нет — мягкое приглашение записать
const myCircle = useMyCircle()
const peopleCards = ref<Card[] | null>(null)
void api.cards().then((c) => { peopleCards.value = c }).catch(() => {})
// «Где сейчас»: статус карты прямо на главной
const geo = ref<Geo | null>(null)
async function loadGeo() { try { geo.value = await api.geo() } catch { /* карта не главное */ } }
void loadGeo()
usePolling(loadGeo, 60_000)
const geoLine = computed(() => {
  const g = geo.value
  if (!g?.enabled) return t('map.off_title', { name: session.family?.elder_name ?? '' })
  if (!g.last) return t('map.no_home')
  const n = Math.round((Date.now() - new Date(g.last.at).getTime()) / 60_000)
  const when = n < 1 ? t('map.now') : t('map.ago', { n })
  const where = g.inside === false ? t('map.outside') : g.inside ? t('map.inside') : t('map.no_home')
  return `${where} · ${when}${g.last.battery != null ? ' · ' + t('map.battery', { n: g.last.battery }) : ''}`
})
const noChannel = computed(() => !!session.family && !session.family.relatives.some((r) => r.telegram_linked || !!r.email))
const askCircle = computed(() => peopleCards.value !== null && !myCircle.hasMine(peopleCards.value))
</script>

<template>
  <div>
    <Toast />
    <!-- шапка: мягкий индиго-градиент, как в референсе -->
    <header class="header-gradient safe-t px-5 pb-16 text-white lg:hidden">
      <div class="flex items-center gap-3 pt-4">
        <img v-if="family.elder_photo_url" :src="family.elder_photo_url" alt="" class="size-11 shrink-0 rounded-2xl object-cover ring-2 ring-white/30" />
        <span v-else class="grid size-11 shrink-0 place-items-center rounded-2xl bg-white/20 text-h3">{{ family.elder_name.charAt(0) }}</span>
        <div class="min-w-0 flex-1">
          <p class="truncate text-h3 font-semibold">{{ family.elder_name }}</p>
        </div>
        <RouterLink to="/app/family" class="press grid size-11 shrink-0 place-items-center rounded-full text-white/90" :aria-label="t('nav.family')" :title="t('nav.family')">
          <Settings class="size-6" :stroke-width="1.75" aria-hidden="true" />
        </RouterLink>
      </div>
      <div class="mt-3"><PhoneStatusPill :family="family" /></div>

      <h1 class="mt-6 text-h1 font-semibold break-words">
        <span class="font-normal text-white/85">{{ greeting }},</span>
        <span class="block">{{ family.me.name }}</span>
      </h1>

      <!-- стеклянные плитки, как «Мій баланс / Нові кейси» -->
      <div v-if="data && items.length" class="stagger mt-5 grid grid-cols-3 gap-2.5">
        <div class="rounded-tile bg-white/15 px-3 py-3 ring-1 ring-white/20 backdrop-blur-md">
          <p class="text-h2 tabular">{{ doneCount }}/{{ items.length }}</p>
          <p class="mt-1 text-caption text-white/80">{{ t('status.done') }}</p>
        </div>
        <div class="rounded-tile bg-white/15 px-3 py-3 ring-1 ring-white/20 backdrop-blur-md">
          <p class="text-h2 tabular">{{ tileClean.num }}</p>
          <p class="mt-1 text-caption text-white/80 break-words">{{ tileClean.label }}</p>
        </div>
        <div class="rounded-tile bg-white/15 px-3 py-3 ring-1 ring-white/20 backdrop-blur-md">
          <p class="text-h2 tabular">{{ tileMissed.num }}</p>
          <p class="mt-1 text-caption text-white/80 break-words">{{ tileMissed.label }}</p>
        </div>
      </div>
    </header>

    <!-- лист поверх шапки -->
    <!-- композер, lg -->
    <form class="mb-6 hidden rounded-card bg-surface p-4 shadow-soft lg:block" @submit.prevent="compose">
      <div class="flex items-center gap-3">
        <img v-if="family.elder_photo_url" :src="family.elder_photo_url" alt="" class="size-11 shrink-0 rounded-full object-cover" />
        <span v-else class="grid size-11 shrink-0 place-items-center rounded-full bg-indigo-soft text-h3 font-bold text-primary">{{ family.elder_name.charAt(0) }}</span>
        <label class="relative min-w-0 flex-1">
          <span class="sr-only">{{ t('nav.add') }}</span>
          <input
            v-model="draft" type="text" :placeholder="t('desk.compose', { name: family.elder_name })"
            class="h-12 w-full rounded-full bg-canvas pr-12 pl-5 text-small text-ink outline-none placeholder:text-muted transition-shadow duration-200 focus:ring-2 focus:ring-primary/30"
          />
          <Sparkles class="pointer-events-none absolute top-1/2 right-4 size-5 -translate-y-1/2 text-primary/60" aria-hidden="true" />
        </label>
        <button type="submit" class="press btn h-12 shrink-0 rounded-full bg-indigo-soft px-6 text-small font-semibold text-primary hover:bg-primary hover:text-on-primary">{{ t('desk.parse') }}</button>
      </div>
      <div class="mt-3 flex flex-wrap items-center gap-0.5 border-t border-line pt-3">
        <RouterLink to="/app/add" class="press inline-flex h-9 items-center gap-1.5 rounded-full px-2.5 text-[0.875rem] font-medium text-muted transition-colors hover:bg-canvas hover:text-ink">
          <Camera class="size-[18px] text-primary" aria-hidden="true" /> {{ t('desk.photo') }}
        </RouterLink>
        <button
          v-for="(k, idx) in tpl" :key="k" type="button"
          class="press h-9 items-center gap-1 rounded-full px-2.5 text-[0.875rem] font-medium text-muted transition-colors hover:bg-canvas hover:text-ink"
          :class="idx === 2 ? 'hidden min-[1400px]:inline-flex' : 'inline-flex'" @click="insertTpl(k)"
        >
          <span class="font-semibold text-primary">+</span> {{ t(tplLabel[k]) }}
        </button>
        <RouterLink to="/app/tasks/new" class="press ml-auto inline-flex h-9 items-center gap-1.5 rounded-full px-2.5 text-[0.875rem] font-medium text-muted transition-colors hover:bg-canvas hover:text-ink">
          <PenLine class="size-[18px]" aria-hidden="true" /> {{ t('desk.manual') }}
        </RouterLink>
      </div>
    </form>

    <section class="relative -mt-8 rounded-t-sheet bg-canvas px-5 pt-5 lg:mt-0 lg:rounded-none lg:bg-transparent lg:px-0 lg:pt-0">
      <!-- первая загрузка -->
      <div v-if="!data && !failed" class="space-y-3">
        <Skeleton :rows="1" h="h-24" />
        <div class="flex gap-2"><div v-for="i in 4" :key="i" class="h-10 w-24 skeleton rounded-full" /></div>
        <Skeleton :rows="3" h="h-24" />
      </div>

      <!-- ошибка загрузки: словами и с выходом -->
      <div v-else-if="!data" class="rounded-card bg-surface p-5 text-center shadow-soft">
        <p class="text-body">{{ t('core.load_error') }}</p>
        <Button class="mt-4" variant="secondary" @click="reload()"><RotateCw class="size-5" aria-hidden="true" />{{ t('common.retry') }}</Button>
      </div>

      <template v-else>
        <!-- пропуск -->
        <div v-if="missed" class="mx-rise mb-5 rounded-card bg-surface p-4 shadow-soft ring-1 ring-coral" role="alert">
          <div class="flex items-start gap-3">
            <span class="grid size-11 shrink-0 place-items-center rounded-2xl bg-coral text-coral-ink"><TriangleAlert class="size-5" :stroke-width="2" aria-hidden="true" /></span>
            <div class="min-w-0">
              <p class="text-h3 break-words">{{ t('today.missed', { task: missed.task.title, time: f.hhmm(missed.scheduled_at, tz) }) }}</p>
              <p v-if="missed.notified_names.length" class="mt-1 text-small text-muted">{{ t('core.notified', { names: missed.notified_names.join(', ') }) }}</p>
            </div>
          </div>
          <div class="mt-4 grid grid-cols-1 gap-2 min-[400px]:grid-cols-2">
            <button type="button" class="press btn btn-primary flex min-h-12 items-center justify-center rounded-full bg-primary px-4 text-small font-semibold text-on-primary disabled:opacity-50" :disabled="!!busy" @click="onMissed('ill_call')">{{ t('action.ill_call') }}</button>
            <button type="button" class="press btn btn-soft flex min-h-12 items-center justify-center rounded-full bg-indigo-soft px-4 text-small font-semibold text-primary disabled:opacity-50" :disabled="!!busy" @click="onMissed('done')">{{ t('action.already_done') }}</button>
          </div>
        </div>

        <!-- никому не дойдут пропуски и SOS -->
        <div v-if="noChannel" class="mx-rise mb-5 rounded-card bg-surface p-4 shadow-soft ring-1 ring-coral" role="alert">
          <p class="text-h3">{{ t('today.no_channel_title') }}</p>
          <p class="mt-1 text-small text-muted">{{ t('today.no_channel_text') }}</p>
          <RouterLink to="/app/family" class="press btn btn-primary mt-3 inline-flex min-h-12 items-center rounded-full bg-primary px-5 text-small font-semibold text-on-primary">{{ t('today.no_channel_btn') }}</RouterLink>
        </div>

        <!-- где сейчас близкий -->
        <RouterLink to="/app/map" class="press card-link mx-rise mb-5 flex items-center gap-3.5 rounded-card bg-surface p-4 shadow-soft [--d:40ms]"
          :class="geo?.inside === false ? 'ring-2 ring-coral' : ''">
          <span class="grid size-12 shrink-0 place-items-center rounded-full" :class="geo?.inside === false ? 'icon-ring relative bg-coral text-coral-ink' : 'bg-indigo-soft text-primary'">
            <MapPin class="size-6" aria-hidden="true" />
          </span>
          <span class="min-w-0 flex-1">
            <span class="block text-h3">{{ t('map.where', { name: session.family?.elder_name ?? '' }) }}</span>
            <span class="block truncate text-small text-muted">{{ geoLine }}</span>
          </span>
          <ChevronRight class="chev-nudge size-5 shrink-0 text-muted" aria-hidden="true" />
        </RouterLink>

        <!-- свой кружок для «Кто это?» -->
        <div v-if="askCircle" class="mx-rise mb-5 flex items-center gap-3.5 rounded-card bg-surface p-4 shadow-soft">
          <span class="grid size-14 shrink-0 place-items-center rounded-full bg-lime text-lime-ink"><Video class="size-6" aria-hidden="true" /></span>
          <div class="min-w-0 flex-1">
            <p class="text-h3">{{ t('circle.mine_title', { name: session.family?.elder_name ?? '' }) }}</p>
            <p class="mt-0.5 text-small text-muted">{{ t('circle.mine_text', { name: session.family?.elder_name ?? '' }) }}</p>
            <Button class="mt-3" size="sm" :loading="myCircle.opening.value" @click="myCircle.open()">{{ t('circle.mine_btn') }}</Button>
          </div>
        </div>

        <!-- пусто -->
        <div v-if="!items.length" class="mx-rise flex flex-col items-center rounded-card bg-surface px-6 py-10 text-center shadow-soft">
          <TaskIcon icon="calendar" :size="96" class="sun-float" />
          <h2 class="mt-4 text-h2">{{ t('today.empty_title') }}</h2>
          <p class="mt-2 max-w-sm text-body text-muted">{{ t('today.empty_text') }}</p>
          <RouterLink to="/app/add" class="press btn btn-primary mt-6 inline-flex min-h-14 items-center gap-2 rounded-full bg-primary px-6 font-semibold text-on-primary shadow-[0_6px_16px_-6px_rgb(91_95_239/0.5)]">
            <Plus class="size-5" aria-hidden="true" /> {{ t('nav.add') }}
          </RouterLink>
        </div>

        <template v-else>
          <!-- «Келесі»: белая карточка, как «Кардіологічний форум» -->
          <div v-if="next" class="mx-rise rounded-card bg-surface p-4 shadow-soft [--d:80ms]">
            <div class="flex items-center gap-3.5">
              <span class="grid size-14 shrink-0 place-items-center rounded-2xl bg-indigo-soft">
                <TaskIcon :icon="next.task.icon" :size="40" class="size-10" />
              </span>
              <div class="min-w-0 flex-1">
                <p class="text-caption font-medium text-primary">{{ t('today.next') }} · <span class="tabular">{{ f.hhmm(next.scheduled_at, tz) }}</span></p>
                <p class="mt-0.5 text-h3 break-words">{{ next.task.title }}</p>
                <p v-if="next.task.hint" class="mt-0.5 text-small text-muted break-words">{{ next.task.hint }}</p>
              </div>
            </div>
            <button type="button" class="press btn btn-soft group mt-4 flex min-h-12 w-full items-center justify-center gap-2 rounded-full bg-indigo-soft px-5 text-small font-semibold text-primary disabled:opacity-50" :disabled="busy === 'remind'" @click="remindNow">
              <BellRing class="size-[18px] origin-top transition-transform duration-300 ease-soft group-hover:rotate-12" aria-hidden="true" /> {{ t('action.remind_now') }}
            </button>
          </div>

          <!-- план дня -->
          <div class="mt-7 mb-3 flex items-center justify-between gap-3 lg:mt-8">
            <h2 class="text-h2">{{ t('today.plan') }}</h2>
          </div>
          <div class="no-scrollbar -mx-5 mb-4 flex snap-x scroll-px-5 gap-2 overflow-x-auto px-5 pb-1 lg:mx-0 lg:px-0" role="group">
            <Chip v-for="k in filters" :key="k" class="snap-start" :active="filter === k" @click="filter = k">{{ t(`filter.${k}`) }}</Chip>
          </div>
          <div class="stagger grid grid-cols-1 gap-3 md:grid-cols-2">
            <TaskRow v-for="i in shown" :key="`${i.task.id}-${i.scheduled_at}`" :item="i" :tz="tz" />
          </div>
        </template>
      </template>
    </section>
  </div>
</template>
