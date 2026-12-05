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
    <div :key="event.id" class="flex flex-col animate-sheet-up">
      <p class="text-[1.375rem] leading-7 font-medium text-muted tabular">{{ when }}</p>

      <div v-if="event.photo_url" class="relative mt-4">
        <img :src="event.photo_url" alt="" class="h-[min(200px,25dvh)] min-h-36 w-full rounded-[28px] bg-surface-2 object-cover" draggable="false" />
        <span class="absolute -bottom-5 left-4 flex size-20 items-center justify-center rounded-full bg-elder">
          <TaskIcon :icon="event.icon" :size="64" />
        </span>
      </div>
      <TaskIcon v-else :icon="event.icon" :size="64" class="mt-4" />

      <h1 class="text-elder-title tracking-[-0.02em]" :class="event.photo_url ? 'mt-7' : 'mt-3'">{{ event.title }}</h1>

      <div class="relative mt-3">
        <p v-if="note" role="status" class="rounded-tile bg-indigo-soft px-4 py-3 text-elder-body font-semibold">{{ note }}</p>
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
