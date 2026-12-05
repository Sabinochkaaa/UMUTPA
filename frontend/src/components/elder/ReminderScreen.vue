<script setup lang="ts">
// 3.3 Напоминание: фото-подсказка, 3D-иконка, название, фраза, «Дайын» внизу.
import { computed } from 'vue'
import { Mic, RotateCcw, Volume2 } from 'lucide-vue-next'
import type { ElderEvent } from '../../api/types'
import { useElder } from '../../composables/elder/useElder'
import TaskIcon from '../ui/TaskIcon.vue'
import ElderLayout from './ElderLayout.vue'
import ElderButton from './ElderButton.vue'
import DoneButton from './DoneButton.vue'

const props = defineProps<{ event: ElderEvent; note?: string; needTap?: boolean }>()
defineEmits<{ done: []; again: []; voice: []; tap: [] }>()
const { t, dateLine, hm } = useElder()
const when = computed(() => `${hm(props.event.scheduled_at)} · ${dateLine(new Date(props.event.scheduled_at))}`)
</script>

<template>
  <ElderLayout>
    <template #hero>
      <p class="text-[1.375rem] leading-7 font-medium text-white/90 tabular">{{ when }}</p>
      <h1 class="mt-2 text-elder-title tracking-[-0.02em]">{{ event.title }}</h1>
    </template>
    <div :key="event.id" class="flex flex-col rounded-card bg-surface p-5 shadow-soft animate-sheet-up">

      <div v-if="event.photo_url" class="relative">
        <img :src="event.photo_url" alt="" class="h-[min(200px,22dvh)] min-h-32 w-full rounded-tile bg-surface-2 object-cover" draggable="false" />
        <span class="icon-ring absolute -bottom-5 left-4 flex size-20 items-center justify-center rounded-full bg-indigo-soft ring-4 ring-surface">
          <TaskIcon :icon="event.icon" :size="64" />
        </span>
      </div>
      <span v-else class="icon-ring relative flex size-20 items-center justify-center rounded-tile bg-indigo-soft">
        <TaskIcon :icon="event.icon" :size="64" />
      </span>

      <div class="relative" :class="event.photo_url ? 'mt-8' : 'mt-4'">
        <p v-if="note" role="status" class="mx-pop rounded-tile bg-indigo-soft px-4 py-3 text-elder-body font-semibold">{{ note }}</p>
        <p v-else class="text-elder-phrase" :class="needTap ? 'invisible' : ''">{{ event.phrase }}</p>
        <button
          v-if="needTap && !note"
          type="button"
          class="press absolute inset-0 flex min-h-24 items-center justify-center gap-3 rounded-card bg-indigo px-5 text-elder-button font-bold text-white"
          @click="$emit('tap')"
        >
          <Volume2 :size="36" :stroke-width="2.5" aria-hidden="true" />
          <span>{{ t('elder.tap_to_listen') }}</span>
        </button>
      </div>
    </div>

    <template #actions>
      <DoneButton :label="t('elder.done')" pulse @click="$emit('done')" />
      <div class="grid grid-cols-2 gap-4">
        <ElderButton :icon="RotateCcw" stack @click="$emit('again')">{{ t('elder.again') }}</ElderButton>
        <ElderButton :icon="Mic" stack @click="$emit('voice')">{{ t('elder.answer_voice') }}</ElderButton>
      </div>
    </template>
  </ElderLayout>
</template>
