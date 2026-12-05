<script setup lang="ts">
// Карточка задачи в черновике: 3D-иконка, название (правится), «Күн сайын · 09:00 · шұғыл», кеңес,
// фраза для пожилого. Поля, в которых агент не уверен, — в рамке amber с «⚠ Агент сенімді емес».
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ChevronDown, TriangleAlert, Trash2 } from 'lucide-vue-next'
import type { DraftTask } from '../../api/types'
import { useFormat } from '../../composables/useFormat'
import { shortTime } from '../../lib/time'
import TaskIcon from '../ui/TaskIcon.vue'
import Toggle from '../ui/Toggle.vue'
import PhraseBlock from './PhraseBlock.vue'
import RepeatEditor from './RepeatEditor.vue'

const task = defineModel<DraftTask>({ required: true })
const props = defineProps<{ elderName: string; lang: string; today: string; uiLang: string }>()
const emit = defineEmits<{ remove: [] }>()
const { t } = useI18n()
const f = useFormat()

type Field = DraftTask['uncertain'][number]
const unsure = (k: Field) => task.value.uncertain.includes(k)
const open = ref(task.value.uncertain.some((u) => u !== 'title'))

function update(patch: Partial<DraftTask>, reviewed: Field[] = []) {
  task.value = { ...task.value, ...patch, uncertain: task.value.uncertain.filter((u) => !reviewed.includes(u)) }
}

const meta = computed(() => {
  const x = task.value
  const r = x.repeat.type === 'once' ? `${t('repeat.once')} · ${f.dateShort(x.repeat.date)}` : f.repeatLabel(x.repeat)
  return [r, x.time ? shortTime(x.time) : '—:—', x.urgent && t('task.urgent_lower')].filter(Boolean).join(' · ')
})

const title = computed({ get: () => task.value.title, set: (v: string) => update({ title: v }, ['title']) })
const time = computed({ get: () => task.value.time, set: (v: string) => update({ time: v }, ['time']) })
const repeat = computed({ get: () => task.value.repeat, set: (v) => update({ repeat: v }, ['repeat', 'date']) })
const urgent = computed({ get: () => task.value.urgent, set: (v: boolean) => update({ urgent: v }) })
const hint = computed({ get: () => task.value.hint, set: (v: string) => update({ hint: v }, ['hint']) })
const phrase = computed({ get: () => task.value.phrase, set: (v: string) => update({ phrase: v }) })
const showRelative = computed(() => props.uiLang !== props.lang && task.value.title_relative && task.value.title_relative !== task.value.title)
const amber = (k: Field) => (unsure(k) ? 'border-amber' : 'border-transparent')
</script>

<template>
  <article class="rounded-card bg-surface shadow-soft p-5 text-ink">
    <div class="flex items-start gap-3">
      <TaskIcon :icon="task.icon" :size="56" class="size-12 min-[380px]:size-14" />
      <div class="min-w-0 flex-1">
        <input
          v-model.lazy="title" :aria-label="t('task.name')" :lang="lang"
          class="-mx-2 w-[calc(100%+1rem)] rounded-thumb border-[1.5px] bg-transparent px-2 py-1 text-h3 outline-none focus:border-indigo focus:bg-surface-2"
          :class="amber('title')"
        />
        <p v-if="showRelative" class="text-caption text-muted">{{ task.title_relative }}</p>
        <p class="mt-1 text-small font-medium text-muted tabular">{{ meta }}</p>
      </div>
    </div>
    <p v-if="task.hint && !open" class="mt-3 text-small break-words">{{ t('draft.hint', { text: task.hint }) }}</p>

    <p v-if="task.uncertain.length" class="mt-3 flex items-center gap-2 rounded-full bg-amber px-3 py-1.5 text-caption font-semibold text-amber-ink">
      <TriangleAlert class="size-4 shrink-0" :stroke-width="2.5" aria-hidden="true" /> {{ t('draft.unsure') }}
    </p>

    <!-- время, повтор, срочность, подсказка -->
    <button type="button" class="press mt-3 flex min-h-12 w-full items-center justify-between rounded-full bg-surface-2 px-4 text-small font-semibold" :aria-expanded="open" @click="open = !open">
      {{ t('core.params') }}
      <ChevronDown class="size-5 transition-transform duration-200" :class="open && 'rotate-180'" aria-hidden="true" />
    </button>
    <div v-if="open" class="mt-4 space-y-4">
      <label class="block">
        <span class="mb-1 block text-caption font-medium text-muted">{{ t('task.time') }}</span>
        <input v-model="time" type="time" class="h-12 w-full rounded-thumb border-[1.5px] bg-surface-2 px-3 text-body text-ink tabular" :class="amber('time')" />
      </label>
      <div>
        <span class="mb-2 block text-caption font-medium text-muted">{{ t('task.repeat') }}</span>
        <RepeatEditor v-model="repeat" :today="today" :warn="unsure('repeat')" :warn-date="unsure('date')" />
      </div>
      <Toggle v-model="urgent" :label="t('task.urgent')" :hint="t('task.urgent_hint')" />
      <label class="block">
        <span class="mb-1 block text-caption font-medium text-muted">{{ t('task.hint') }}</span>
        <input v-model.lazy="hint" type="text" :placeholder="t('core.hint_ph')" class="h-12 w-full rounded-thumb border-[1.5px] bg-surface-2 px-3 text-ink placeholder:text-muted" :class="amber('hint')" />
      </label>
    </div>

    <PhraseBlock v-model="phrase" class="mt-4" :name="elderName" :lang="lang" />

    <div class="mt-2 flex justify-end">
      <button type="button" class="press inline-flex min-h-12 items-center gap-2 rounded-full px-3 text-small font-semibold text-coral-ink" @click="emit('remove')">
        <Trash2 class="size-4" aria-hidden="true" /> {{ t('draft.remove') }}
      </button>
    </div>
  </article>
</template>
