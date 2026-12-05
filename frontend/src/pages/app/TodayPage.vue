<script setup lang="ts">
// Сегодня (/app): индиго-шапка с телефоном на связи и приветствием, лист с пропуском,
// чипами, карточкой «Келесі», планом дня и плитками недели. Тихое обновление раз в 15 с.
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { RouterLink } from 'vue-router'
import { Settings, TriangleAlert, Plus, RotateCw } from 'lucide-vue-next'
import { api } from '../../api'
import type { TaskType, Today } from '../../api/types'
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
</script>

<template>
  <div class="lg:px-8 lg:pt-6">
    <Toast />
    <!-- шапка: индиго-градиент -->
    <header class="header-gradient safe-t px-5 pb-12 text-white lg:rounded-sheet lg:px-8">
      <div class="flex items-center gap-3 pt-4">
        <img v-if="family.elder_photo_url" :src="family.elder_photo_url" alt="" class="size-11 shrink-0 rounded-full object-cover ring-2 ring-white/40" />
        <span v-else class="grid size-11 shrink-0 place-items-center rounded-full bg-white/20 text-h3">{{ family.elder_name.charAt(0) }}</span>
        <div class="min-w-0 flex-1">
          <p class="truncate text-body font-semibold">{{ family.elder_name }}</p>
        </div>
        <RouterLink to="/app/family" class="press grid size-12 shrink-0 place-items-center rounded-full bg-white/20 text-white lg:hidden" :aria-label="t('nav.family')" :title="t('nav.family')">
          <Settings class="size-[22px]" aria-hidden="true" />
        </RouterLink>
      </div>
      <div class="mt-3"><PhoneStatusPill :family="family" /></div>
      <h1 class="mt-6 text-h1 break-words">
        <span class="font-normal">{{ greeting }},</span><br />
        <span class="font-extrabold">{{ family.me.name }}</span>
      </h1>
      <p class="mt-2 min-h-6 text-body text-white/80">
        <template v-if="data">{{ t('today.summary', { n: items.length, m: doneCount }) }}</template>
      </p>
    </header>

    <!-- лист поверх шапки -->
    <section class="relative -mt-6 rounded-t-sheet bg-canvas px-5 pt-6 lg:rounded-sheet lg:px-0">
      <!-- первая загрузка -->
      <div v-if="!data && !failed" class="space-y-3">
        <div class="flex gap-2"><div v-for="i in 4" :key="i" class="h-10 w-24 animate-shimmer rounded-full bg-surface-2" /></div>
        <Skeleton :rows="1" h="h-48" />
        <Skeleton :rows="3" h="h-28" />
      </div>

      <!-- ошибка загрузки: словами и с выходом -->
      <div v-else-if="!data" class="rounded-card bg-surface p-5 text-center">
        <p class="text-body">{{ t('core.load_error') }}</p>
        <Button class="mt-4" variant="secondary" @click="reload()"><RotateCw class="size-5" aria-hidden="true" />{{ t('common.retry') }}</Button>
      </div>

      <template v-else>
        <!-- пропуск -->
        <div v-if="missed" class="mb-6 rounded-card bg-coral p-5 text-[#111]" role="alert">
          <div class="flex items-start gap-3">
            <span class="grid size-10 shrink-0 place-items-center rounded-full bg-[#111] text-coral"><TriangleAlert class="size-5" :stroke-width="2.5" aria-hidden="true" /></span>
            <div class="min-w-0">
              <p class="text-h3 break-words">{{ t('today.missed', { task: missed.task.title, time: f.hhmm(missed.scheduled_at, tz) }) }}</p>
              <p v-if="missed.notified_names.length" class="mt-1 text-small font-medium">{{ t('core.notified', { names: missed.notified_names.join(', ') }) }}</p>
            </div>
          </div>
          <div class="mt-4 grid grid-cols-1 gap-2 min-[400px]:grid-cols-2">
            <button type="button" class="press flex min-h-12 items-center justify-center rounded-full bg-[#111] px-4 text-small font-semibold text-white disabled:opacity-50" :disabled="!!busy" @click="onMissed('ill_call')">{{ t('action.ill_call') }}</button>
            <button type="button" class="press flex min-h-12 items-center justify-center rounded-full bg-white/70 px-4 text-small font-semibold text-[#111] disabled:opacity-50" :disabled="!!busy" @click="onMissed('done')">{{ t('action.already_done') }}</button>
          </div>
        </div>

        <!-- пусто -->
        <div v-if="!items.length" class="flex flex-col items-center rounded-card bg-surface px-6 py-10 text-center">
          <TaskIcon icon="calendar" :size="96" />
          <h2 class="mt-4 text-h2">{{ t('today.empty_title') }}</h2>
          <p class="mt-2 max-w-sm text-body text-muted">{{ t('today.empty_text') }}</p>
          <RouterLink to="/app/add" class="press mt-6 inline-flex min-h-14 items-center gap-2 rounded-full bg-ink px-6 font-semibold text-on-ink">
            <Plus class="size-5" aria-hidden="true" /> {{ t('nav.add') }}
          </RouterLink>
        </div>

        <template v-else>
          <!-- чипы -->
          <div class="no-scrollbar -mx-5 flex snap-x scroll-px-5 gap-2 overflow-x-auto px-5 pb-1 lg:mx-0 lg:px-0" role="group">
            <Chip v-for="k in filters" :key="k" class="snap-start" :active="filter === k" @click="filter = k">{{ t(`filter.${k}`) }}</Chip>
          </div>

          <!-- «Келесі»: инверсия -->
          <div v-if="next" class="relative mt-6 overflow-hidden rounded-card bg-ink p-5 text-on-ink">
            <span class="inline-flex h-7 items-center rounded-full bg-lime px-3 text-caption font-bold text-[#111]">{{ t('today.next') }}</span>
            <TaskIcon :icon="next.task.icon" :size="88" class="absolute top-4 right-4 size-[72px] min-[380px]:size-[88px]" />
            <p class="mt-4 text-h2 tabular">{{ f.hhmm(next.scheduled_at, tz) }}</p>
            <p class="mt-1 pr-24 text-h3 break-words">{{ next.task.title }}</p>
            <p v-if="next.task.hint" class="mt-1 text-small opacity-70 break-words">{{ next.task.hint }}</p>
            <button type="button" class="press mt-5 inline-flex min-h-12 items-center rounded-full bg-lime px-5 text-small font-semibold text-[#111] disabled:opacity-50" :disabled="busy === 'remind'" @click="remindNow">
              {{ t('action.remind_now') }}
            </button>
          </div>

          <!-- план дня -->
          <h2 class="mt-8 mb-4 text-h2">{{ t('today.plan') }}</h2>
          <div class="grid grid-cols-1 gap-3 md:grid-cols-2">
            <TaskRow v-for="i in shown" :key="`${i.task.id}-${i.scheduled_at}`" :item="i" :tz="tz" />
          </div>
          <!-- плитки недели -->
          <div class="mt-8 grid grid-cols-2 gap-3">
            <div class="flex flex-col justify-between rounded-card bg-lime p-5 text-[#111]">
              <p class="text-display tabular">{{ tileClean.num }}</p>
              <p class="mt-2 text-small font-medium">{{ tileClean.label }}</p>
            </div>
            <div class="flex flex-col justify-between rounded-card bg-surface p-5">
              <p class="text-display tabular" :class="(data.missed_week ?? 0) > 0 && 'text-coral-ink'">{{ tileMissed.num }}</p>
              <p class="mt-2 text-small font-medium text-muted">{{ tileMissed.label }}</p>
            </div>
          </div>
        </template>
      </template>
    </section>
  </div>
</template>
