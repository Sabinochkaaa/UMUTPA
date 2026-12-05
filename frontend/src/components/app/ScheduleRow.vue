<script setup lang="ts">
// Строка расписания: 09:00 · название · статус (на прошедших днях — итоговый).
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import type { ScheduleItem } from '../../api/types'
import { useFormat } from '../../composables/useFormat'
import TaskIcon from '../ui/TaskIcon.vue'
import StatusChip from '../ui/StatusChip.vue'

const props = defineProps<{ item: ScheduleItem; tz: string; showStatus: boolean }>()
const f = useFormat()
const time = computed(() => {
  const e = props.item.event
  if (e?.status === 'done' && e.confirmed_at) return f.hmm(e.confirmed_at, props.tz)
  return null
})
</script>

<template>
  <RouterLink :to="`/app/tasks/${item.task.id}`" class="press card-link flex min-h-16 items-center gap-3 rounded-tile bg-surface shadow-soft px-4 py-3 text-ink">
    <span class="w-14 shrink-0 text-body font-semibold tabular">{{ f.hhmm(item.scheduled_at, tz) }}</span>
    <span class="min-w-0 flex-1">
      <span class="block text-body font-semibold break-words">{{ item.task.title }}</span>
      <StatusChip v-if="showStatus" class="mt-1" :status="item.event?.status ?? null" :time="time" />
    </span>
    <TaskIcon :icon="item.task.icon" :size="40" />
  </RouterLink>
</template>
