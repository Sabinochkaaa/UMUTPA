<script setup lang="ts">
// Карточка задачи: слева время (h2), в центре название (h3) и подсказка, справа 3D-иконка, внизу статус.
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
  <RouterLink :to="`/app/tasks/${item.task.id}`" class="press block rounded-card bg-surface p-5 text-ink">
    <div class="flex items-start gap-3">
      <span class="w-[4.25rem] shrink-0 text-h2 tabular">{{ f.hhmm(item.scheduled_at, tz) }}</span>
      <span class="min-w-0 flex-1">
        <span class="block text-h3 break-words">{{ item.task.title }}</span>
        <span v-if="item.task.hint" class="mt-1 block text-small text-muted break-words">{{ item.task.hint }}</span>
      </span>
      <TaskIcon :icon="item.task.icon" :size="56" class="-my-1 size-12 min-[380px]:size-14" />
    </div>
    <div v-if="showStatus" class="mt-3 pl-[5rem]">
      <StatusChip :status="ev?.status ?? null" :time="statusTime" />
    </div>
  </RouterLink>
</template>
