<script setup lang="ts">
// Задача (/app/tasks/new и /app/tasks/:id): тип, название, время, повтор, срочность, подсказка, фото,
// фраза (Тыңдау / Қайта құрастыру), «Еске салу», история 7 дней, «Қазір еске салу», удаление.
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import { Camera, Check, Clock, BellRing, X, Circle, Minus, Trash2, RefreshCw, BellPlus, Loader2 } from 'lucide-vue-next'
import { api } from '../../api'
import type { EventStatus, Repeat, TaskIcon as TaskIconName, TaskType } from '../../api/types'
import { useSession } from '../../stores/session'
import { confirmDialog, haptic, useMainButton } from '../../composables/useTelegram'
import { localParts, weekdayIso } from '../../lib/time'
import Chip from '../../components/ui/Chip.vue'
import Button from '../../components/ui/Button.vue'
import Toggle from '../../components/ui/Toggle.vue'
import Skeleton from '../../components/ui/Skeleton.vue'
import TaskIcon from '../../components/ui/TaskIcon.vue'
import ErrorText from '../../components/ui/ErrorText.vue'
import PhraseBlock from '../../components/app/PhraseBlock.vue'
import RepeatEditor from '../../components/app/RepeatEditor.vue'
import BottomBar from '../../components/app/BottomBar.vue'
import Toast from '../../components/app/Toast.vue'
import { useToast } from '../../components/app/useToast'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const session = useSession()
const toast = useToast()
const family = computed(() => session.family!)
const today = computed(() => localParts(new Date(), family.value.tz).date)

const id = computed(() => (route.params.id ? Number(route.params.id) : null))
const isNew = computed(() => id.value === null)

interface Form {
  type: TaskType; icon: TaskIconName; title: string; time: string; repeat: Repeat
  urgent: boolean; hint: string; photo_url: string | null; active: boolean; phrase: string
}
const blank = (): Form => ({ type: 'med', icon: 'pill', title: '', time: '09:00', repeat: { type: 'daily' }, urgent: false, hint: '', photo_url: null, active: true, phrase: '' })
const form = reactive<Form>(blank())
const savedTitle = ref('')
const audioUrl = ref<string | null>(null)
const history = ref<{ date: string; status: EventStatus | null }[]>([])
const loading = ref(false)
const notFound = ref(false)
const saving = ref(false)
const busy = ref<string | null>(null)
const error = ref<string | null>(null)

async function load() {
  error.value = null
  notFound.value = false
  if (id.value === null) { Object.assign(form, blank()); history.value = []; return }
  loading.value = true
  try {
    const task = await api.task(id.value)
    Object.assign(form, {
      type: task.type, icon: task.icon, title: task.title, time: task.time, repeat: task.repeat, urgent: task.urgent,
      hint: task.hint, photo_url: task.photo_url, active: task.active, phrase: task.phrase,
    })
    savedTitle.value = task.title
    audioUrl.value = task.audio_url
    history.value = task.history
  } catch {
    notFound.value = true
  } finally {
    loading.value = false
  }
}
// /tasks/new и /tasks/:id — один компонент: после создания адрес меняется, данные перечитываем
watch(id, load, { immediate: true })

// ---- тип: иконка по умолчанию
const TYPES: TaskType[] = ['med', 'meeting', 'task']
const TYPE_ICON: Record<TaskType, TaskIconName> = { med: 'pill', meeting: 'doctor', task: 'other' }
function setType(x: TaskType) {
  if (form.type === x) return
  form.type = x
  if (x !== 'task' || form.icon === 'pill' || form.icon === 'doctor') form.icon = TYPE_ICON[x]
}

// ---- фото
const fileInput = ref<HTMLInputElement | null>(null)
async function pickPhoto(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  busy.value = 'photo'
  try {
    form.photo_url = (await api.uploadPhoto(file)).url
  } catch {
    haptic.error()
    error.value = t('error.save')
  } finally {
    busy.value = null
  }
}

// ---- сохранение
async function save() {
  if (saving.value) return
  error.value = null
  if (!form.title.trim() || !form.time) { haptic.error(); error.value = t('core.need_title_time'); return }
  if (form.repeat.type === 'weekly' && !form.repeat.days.length) { haptic.error(); error.value = t('core.need_days'); return }
  saving.value = true
  const body = {
    type: form.type, icon: form.icon, title: form.title.trim(), time: form.time, repeat: JSON.parse(JSON.stringify(form.repeat)) as Repeat, urgent: form.urgent,
    hint: form.hint.trim(), photo_url: form.photo_url, active: form.active,
  }
  try {
    if (id.value === null) {
      await api.createTask(body)
      haptic.success()
      toast.show(t('common.saved'))
      router.replace('/app')
    } else {
      const task = await api.patchTask(id.value, { ...body, phrase: form.phrase || undefined })
      form.phrase = task.phrase
      savedTitle.value = task.title
      audioUrl.value = task.audio_url
      haptic.success()
      toast.show(t('common.saved'))
      router.replace('/app')
    }
  } catch {
    haptic.error()
    error.value = t('error.save')
  } finally {
    saving.value = false
  }
}
const tgMain = useMainButton({ text: computed(() => t('common.save')), onClick: save, loading: saving })

async function rephrase() {
  if (id.value === null) return
  busy.value = 'phrase'
  try {
    const task = await api.patchTask(id.value, { regenerate_phrase: true })
    form.phrase = task.phrase
    audioUrl.value = task.audio_url
    haptic.success()
  } catch {
    haptic.error()
    error.value = t('error.save')
  } finally {
    busy.value = null
  }
}
// фразу правят руками — старое аудио больше не подходит
function setPhrase(v: string) {
  form.phrase = v
  audioUrl.value = null
}

async function remindNow() {
  if (id.value === null) return
  busy.value = 'remind'
  try {
    await api.remindNow(id.value)
    haptic.success()
    toast.show(t('core.remind_sent'))
  } catch {
    haptic.error()
    error.value = t('error.save')
  } finally {
    busy.value = null
  }
}

async function remove() {
  if (id.value === null) return
  if (!(await confirmDialog(t('task.delete_confirm', { task: savedTitle.value || form.title })))) return
  busy.value = 'delete'
  try {
    await api.deleteTask(id.value)
    haptic.success()
    router.replace('/app')
  } catch {
    haptic.error()
    error.value = t('error.save')
  } finally {
    busy.value = null
  }
}

// ---- история: цвет, иконка и слово
const H_ICON = { pending: Circle, reminded: BellRing, done: Check, snoozed: Clock, missed: X } as const
const H_BG = { pending: 'bg-surface-2 text-ink', reminded: 'bg-indigo-soft text-primary', done: 'bg-lime text-lime-ink', snoozed: 'bg-amber text-amber-ink', missed: 'bg-coral text-coral-ink' } as const
const historyLabel = (h: { date: string; status: EventStatus | null }) =>
  `${t(`weekday.${weekdayIso(h.date)}`)}: ${h.status ? t(`status.${h.status}`) : t('core.no_data')}`

const label = 'mb-2 block text-caption font-medium text-muted'
const input = 'h-12 w-full rounded-thumb border-[1.5px] border-transparent bg-surface-2 px-3 text-ink outline-none placeholder:text-muted focus:border-indigo'
</script>

<template>
  <div class="mx-auto max-w-2xl px-5 pt-6 pb-32 lg:mx-0 lg:max-w-none lg:px-0 lg:pt-0 lg:pb-0">
    <Toast />
    <header class="mb-6 flex items-center gap-3">
      <TaskIcon :key="form.icon" :icon="form.icon" :size="56" class="mx-bounce" />
      <h1 class="min-w-0 text-h1 break-words">{{ isNew ? t('core.task_new') : savedTitle || t('core.task') }}</h1>
    </header>

    <Skeleton v-if="loading" :rows="3" h="h-40" />

    <div v-else-if="notFound" class="rounded-card bg-surface shadow-soft p-5">
      <p class="text-body">{{ t('core.not_found') }}</p>
      <Button class="mt-4" variant="secondary" @click="router.replace('/app')">{{ t('action.go_home') }}</Button>
    </div>

    <form v-else class="stagger space-y-3" @submit.prevent="save">
      <!-- основное -->
      <section class="space-y-5 rounded-card bg-surface shadow-soft p-5">
        <div>
          <span :class="label">{{ t('task.type') }}</span>
          <div class="flex flex-wrap gap-2">
            <Chip v-for="x in TYPES" :key="x" :active="form.type === x" @click="setType(x)">
              <TaskIcon :icon="TYPE_ICON[x] === 'other' && form.type === 'task' ? form.icon : TYPE_ICON[x]" :size="24" />{{ t(`type.${x}`) }}
            </Chip>
          </div>
        </div>
        <label class="block">
          <span :class="label">{{ t('task.name') }}</span>
          <input v-model="form.title" type="text" :class="input" :placeholder="t('core.title_ph')" :lang="family.language" required />
        </label>
        <label class="block">
          <span :class="label">{{ t('task.time') }}</span>
          <input v-model="form.time" type="time" :class="[input, 'tabular']" required />
        </label>
        <div>
          <span :class="label">{{ t('task.repeat') }}</span>
          <RepeatEditor v-model="form.repeat" :today="today" />
        </div>
        <Toggle v-model="form.urgent" :label="t('task.urgent')" :hint="t('task.urgent_hint')" />
      </section>

      <!-- подсказка и фото -->
      <section class="space-y-5 rounded-card bg-surface shadow-soft p-5">
        <label class="block">
          <span :class="label">{{ t('task.hint') }}</span>
          <input v-model="form.hint" type="text" :class="input" :placeholder="t('core.hint_ph')" :lang="family.language" />
        </label>
        <div>
          <span :class="label">{{ t('task.photo') }}</span>
          <div class="flex flex-wrap items-center gap-3">
            <img v-if="form.photo_url" :src="form.photo_url" alt="" class="size-24 rounded-thumb object-cover" />
            <div class="flex flex-col gap-2">
              <button type="button" class="press inline-flex min-h-12 items-center gap-2 rounded-full border-[1.5px] border-line px-4 text-small font-semibold" :disabled="busy === 'photo'" @click="fileInput?.click()">
                <Loader2 v-if="busy === 'photo'" class="size-5 animate-spin" aria-hidden="true" />
                <Camera v-else class="size-5" aria-hidden="true" /> {{ t('core.photo_add') }}
              </button>
              <button v-if="form.photo_url" type="button" class="press inline-flex min-h-12 items-center gap-2 rounded-full px-4 text-small font-semibold text-coral-ink" @click="form.photo_url = null">
                <X class="size-5" aria-hidden="true" /> {{ t('core.photo_remove') }}
              </button>
            </div>
            <input ref="fileInput" type="file" accept="image/*" capture="environment" class="hidden" @change="pickPhoto" />
          </div>
        </div>
      </section>

      <!-- фраза -->
      <section class="rounded-card bg-surface shadow-soft p-5">
        <PhraseBlock
          v-if="!isNew && form.phrase" :model-value="form.phrase" :name="family.elder_name" :lang="family.language" :audio-url="audioUrl"
          :label="t('task.phrase')" @update:model-value="setPhrase"
        >
          <template #actions>
            <button type="button" class="press inline-flex h-12 items-center gap-2 rounded-full bg-surface px-4 text-small font-semibold" :disabled="busy === 'phrase'" @click="rephrase">
              <RefreshCw class="size-4" :class="busy === 'phrase' && 'animate-spin'" aria-hidden="true" /> {{ t('task.rephrase') }}
            </button>
          </template>
        </PhraseBlock>
        <div v-else>
          <span :class="label">{{ t('task.phrase') }}</span>
          <p class="text-small text-muted">{{ t('core.phrase_later') }}</p>
        </div>
        <div class="mt-4 border-t border-line pt-2">
          <Toggle v-model="form.active" :label="t('task.active')" />
        </div>
      </section>

      <!-- история и действия: только у сохранённой задачи -->
      <section v-if="!isNew" class="rounded-card bg-surface shadow-soft p-5">
        <h2 class="mb-4 text-h3">{{ t('task.history') }}</h2>
        <ol class="grid grid-cols-7 gap-1">
          <li v-for="h in history" :key="h.date" class="flex flex-col items-center gap-1" :aria-label="historyLabel(h)" :title="historyLabel(h)">
            <span v-if="h.status" class="grid size-9 place-items-center rounded-full min-[380px]:size-10" :class="H_BG[h.status]">
              <component :is="H_ICON[h.status]" class="size-4" :stroke-width="3" aria-hidden="true" />
            </span>
            <span v-else class="grid size-9 place-items-center rounded-full border-[1.5px] border-dashed border-line text-muted min-[380px]:size-10">
              <Minus class="size-4" aria-hidden="true" />
            </span>
            <span class="text-caption text-muted" aria-hidden="true">{{ t(`weekday_short.${weekdayIso(h.date)}`) }}</span>
          </li>
        </ol>
        <div class="mt-4 flex flex-wrap gap-x-4 gap-y-1 text-caption text-muted" aria-hidden="true">
          <span v-for="s in (['done', 'missed', 'snoozed'] as const)" :key="s" class="inline-flex items-center gap-1">
            <span class="grid size-4 place-items-center rounded-full" :class="H_BG[s]"><component :is="H_ICON[s]" class="size-2.5" :stroke-width="3" /></span>{{ t(`status.${s}`) }}
          </span>
        </div>
      </section>

      <div v-if="!isNew" class="flex flex-col gap-2 pt-2 sm:flex-row">
        <Button variant="secondary" class="sm:flex-1" :loading="busy === 'remind'" @click="remindNow"><BellPlus class="size-5" aria-hidden="true" />{{ t('action.remind_now') }}</Button>
        <Button variant="danger" class="sm:flex-1" :loading="busy === 'delete'" @click="remove"><Trash2 class="size-5" aria-hidden="true" />{{ t('task.delete') }}</Button>
      </div>

      <ErrorText v-if="tgMain" :text="error" />
    </form>

    <BottomBar v-if="!tgMain && !notFound && !loading">
      <div v-if="error" class="-mt-1 mb-2 text-center"><ErrorText :text="error" /></div>
      <Button block :loading="saving" @click="save">{{ t('common.save') }}</Button>
    </BottomBar>
  </div>
</template>
