<script setup lang="ts">
// Черновик (/app/drafts/:id): «Бәрі дұрыс па?». Без подтверждения в расписание ничего не попадает.
// Правки сохраняются patchDraft({tasks}) через секунду после изменения и перед «Растау».
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { useDebounceFn } from '@vueuse/core'
import { Sparkles } from 'lucide-vue-next'
import { api } from '../../api'
import type { Draft, DraftTask } from '../../api/types'
import { useSession } from '../../stores/session'
import { closingConfirmation, haptic, tg, useMainButton } from '../../composables/useTelegram'
import { addDays, localParts } from '../../lib/time'
import { useFormat } from '../../composables/useFormat'
import { useToast } from '../../components/app/useToast'
import PageTitle from '../../components/ui/PageTitle.vue'
import Skeleton from '../../components/ui/Skeleton.vue'
import Button from '../../components/ui/Button.vue'
import Chip from '../../components/ui/Chip.vue'
import ErrorText from '../../components/ui/ErrorText.vue'
import BottomBar from '../../components/app/BottomBar.vue'
import DraftTaskCard from '../../components/app/DraftTaskCard.vue'

const { t, locale } = useI18n()
const route = useRoute()
const router = useRouter()
const session = useSession()
const family = computed(() => session.family!)
const id = Number(route.params.id)
const toast = useToast()
const fmt = useFormat()
function firstText(first: string | null | undefined): string | null {
  const tz = family.value.tz
  if (!first || Number.isNaN(Date.parse(first))) return null
  const day = localParts(new Date(first), tz).date
  const when = day === today.value ? t('saved.today') : day === addDays(today.value, 1) ? t('saved.tomorrow') : fmt.dateShort(day)
  return `${t('saved.title')}. ${t('saved.first', { when, time: fmt.hmm(first, tz) })}`
}
const today = computed(() => localParts(new Date(), family.value.tz).date)

const draft = ref<Draft | null>(null)
const tasks = ref<DraftTask[]>([])
const loadError = ref(false)
const dirty = ref(false)
const confirming = ref(false)
const rejecting = ref(false)
const answering = ref(false)
const error = ref<string | null>(null)

// reactive-прокси не проходит через structuredClone
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x))

async function load() {
  loadError.value = false
  try {
    const d = await api.draft(id)
    draft.value = d
    tasks.value = clone(d.tasks)
  } catch {
    loadError.value = true
  }
}
load()

// ---- сохранение правок
async function save() {
  if (!dirty.value) return
  const snapshot = clone(tasks.value)
  dirty.value = false
  try {
    draft.value = await api.patchDraft(id, { tasks: snapshot })
  } catch (e) {
    dirty.value = true
    throw e
  }
}
const saveSoon = useDebounceFn(() => save().catch(() => {}), 900)
function edit(i: number, v: DraftTask) {
  tasks.value[i] = v
  dirty.value = true
  error.value = null
  saveSoon()
}
function remove(i: number) {
  tasks.value.splice(i, 1)
  dirty.value = true
  haptic.select()
  saveSoon()
}
watch(dirty, (v) => closingConfirmation(v))
onBeforeUnmount(() => closingConfirmation(false))

// ---- вопрос агента
const otherOpen = ref(false)
const otherTime = ref('')
async function answer(a: string) {
  if (!a || answering.value) return
  answering.value = true
  error.value = null
  try {
    await save()
    const d = await api.patchDraft(id, { answer: a })
    draft.value = d
    tasks.value = clone(d.tasks)
    otherOpen.value = false
    haptic.success()
  } catch {
    haptic.error()
    error.value = t('error.save')
  } finally {
    answering.value = false
  }
}

// ---- подтвердить / отменить
const pending = computed(() => draft.value?.status === 'pending')
const canConfirm = computed(() => pending.value && tasks.value.length > 0 && !confirming.value && !rejecting.value)
async function confirm() {
  if (!canConfirm.value) return
  if (tasks.value.some((x) => !x.time)) { haptic.error(); error.value = t('core.need_time'); return }
  if (tasks.value.some((x) => x.repeat.type === 'weekly' && !x.repeat.days.length)) { haptic.error(); error.value = t('core.need_days'); return }
  confirming.value = true
  error.value = null
  try {
    await save()
    const r = await api.confirmDraft(id)
    haptic.success()
    closingConfirmation(false)
    // Сохранено — сразу на главную; когда прозвучит первое напоминание, говорит всплывающая подсказка.
    toast.show(firstText(r.first_reminder) ?? t('saved.title'), 3500)
    router.replace('/app')
  } catch {
    haptic.error()
    error.value = t('error.save')
  } finally {
    confirming.value = false
  }
}
async function reject() {
  if (rejecting.value || confirming.value) return
  rejecting.value = true
  try {
    await api.rejectDraft(id)
    dirty.value = false
    closingConfirmation(false)
    router.replace('/app')
  } catch {
    haptic.error()
    error.value = t('error.save')
  } finally {
    rejecting.value = false
  }
}

const mainText = computed(() => t('draft.confirm_n', { n: tasks.value.length }))
const tgMain = useMainButton({
  text: mainText, onClick: confirm, loading: confirming,
  disabled: computed(() => !canConfirm.value),
  secondary: { text: computed(() => t('draft.reject')), onClick: reject },
})
const tgSecondary = tgMain && !!tg?.isVersionAtLeast('7.10')
</script>

<template>
  <div class="mx-auto max-w-2xl px-5 pt-6 pb-32 lg:mx-0 lg:max-w-none lg:px-0 lg:pt-0 lg:pb-0">
    <PageTitle :title="t('draft.title')" :subtitle="t('draft.subtitle')" />

    <Skeleton v-if="!draft && !loadError" :rows="2" h="h-72" />

    <div v-else-if="loadError" class="rounded-card bg-surface shadow-soft p-5 text-center">
      <p class="text-body">{{ t('core.load_error') }}</p>
      <Button class="mt-4" variant="secondary" @click="load">{{ t('common.retry') }}</Button>
    </div>

    <template v-else-if="draft">
      <!-- уже подтверждён или отменён -->
      <div v-if="!pending" class="rounded-card bg-surface shadow-soft p-5">
        <p class="text-body">{{ t('core.draft_closed') }}</p>
        <RouterLink to="/app" class="press btn btn-primary mt-4 inline-flex min-h-12 items-center rounded-full bg-primary px-5 font-semibold text-on-primary">{{ t('action.go_home') }}</RouterLink>
      </div>

      <template v-else>
        <div class="stagger space-y-3">
          <DraftTaskCard
            v-for="(task, i) in tasks" :key="i" :model-value="task"
            :elder-name="family.elder_name" :lang="family.language" :ui-lang="locale" :today="today"
            @update:model-value="edit(i, $event)" @remove="remove(i)"
          />
        </div>

        <!-- агент ничего не нашёл -->
        <div v-if="!tasks.length" class="rounded-card bg-surface shadow-soft p-5">
          <p class="text-body">{{ t('core.draft_empty') }}</p>
          <RouterLink to="/app/tasks/new" class="press mt-3 inline-flex min-h-12 items-center font-semibold text-indigo underline underline-offset-4">{{ t('add.manual') }}</RouterLink>
        </div>

        <!-- вопрос агента -->
        <section v-if="draft.question" class="mx-rise mt-3 rounded-card bg-indigo-soft p-5 text-ink" aria-live="polite">
          <p class="flex items-center gap-2 text-caption font-semibold text-indigo"><Sparkles class="size-4" aria-hidden="true" /> {{ t('draft.asks') }}</p>
          <p class="mt-2 text-h3 break-words">{{ draft.question }}</p>
          <div class="mt-4 flex flex-wrap gap-2">
            <Chip v-for="o in draft.options" :key="o" tone="soft" class="tabular" :disabled="answering" @click="answer(o)">{{ o }}</Chip>
            <Chip :active="otherOpen" tone="soft" :disabled="answering" @click="otherOpen = !otherOpen">{{ t('draft.other_time') }}</Chip>
          </div>
          <form v-if="otherOpen" class="mt-3 flex gap-2" @submit.prevent="answer(otherTime)">
            <input v-model="otherTime" type="time" required :aria-label="t('draft.other_time')" class="h-12 min-w-0 flex-1 rounded-full border-[1.5px] border-line bg-surface px-4 text-ink tabular" />
            <Button type="submit" size="sm" :loading="answering" :disabled="!otherTime">{{ t('core.send') }}</Button>
          </form>
        </section>

        <ErrorText v-if="tgMain" :text="error" />

        <!-- в старом Telegram без SecondaryButton отмена остаётся на странице -->
        <div v-if="tgMain && !tgSecondary" class="mt-6 flex justify-center">
          <Button variant="ghost" :loading="rejecting" @click="reject">{{ t('draft.reject') }}</Button>
        </div>

        <BottomBar v-if="!tgMain">
          <div v-if="error" class="-mt-1 mb-2 text-center"><ErrorText :text="error" /></div>
          <div class="flex gap-2">
            <Button variant="secondary" class="shrink-0" :loading="rejecting" :disabled="confirming" @click="reject">{{ t('draft.reject') }}</Button>
            <Button class="min-w-0 flex-1" :loading="confirming" :disabled="!canConfirm" @click="confirm">{{ mainText }}</Button>
          </div>
        </BottomBar>
      </template>
    </template>
  </div>
</template>
