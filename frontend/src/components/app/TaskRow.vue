<script setup lang="ts">
// Карточка задачи (redesign v2): слева 3D-иконка в мягкой плитке, в центре название, подсказка и статус, справа время.
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import type { ScheduleItem } from '../../api/types'
import TaskIcon from '../ui/TaskIcon.vue'
import StatusChip from '../ui/StatusChip.vue'
import { useFormat } from '../../composables/useFormat'

const props = withDefaults(defineProps<{ item: ScheduleItem; tz: string; showStatus?: boolean }>(), { showStatus: true })
const f = useFormat()
const ev = computed(() => props.item.event)
const statusTime = computed(() => {
  const e = ev.value
  if (!e) return null
  if (e.status === 'done' && e.confirmed_at) return f.hmm(e.confirmed_at, props.tz)
  if (e.status === 'snoozed' && e.snoozed_until) return f.hmm(e.snoozed_until, props.tz)
  return null
})
</script>

<template>
  <RouterLink :to="`/app/tasks/${item.task.id}`" class="press card-link group flex items-start gap-3.5 rounded-card bg-surface p-4 text-ink shadow-soft">
    <span class="grid size-14 shrink-0 place-items-center rounded-2xl bg-canvas transition-transform duration-300 ease-soft group-hover:scale-105">
      <TaskIcon :icon="item.task.icon" :size="40" class="size-10" />
    </span>
    <span class="min-w-0 flex-1">
      <span class="flex items-baseline justify-between gap-3">
        <span class="min-w-0 text-h3 break-words">{{ item.task.title }}</span>
        <span class="shrink-0 text-body font-semibold tabular text-ink">{{ f.hhmm(item.scheduled_at, tz) }}</span>
      </span>
      <span v-if="item.task.hint" class="mt-0.5 block text-small text-muted break-words">{{ item.task.hint }}</span>
      <span v-if="showStatus" class="mt-2.5 block">
        <StatusChip :status="ev?.status ?? null" :time="statusTime" />
      </span>
    </span>
  </RouterLink>
</template>
