<script setup lang="ts">
// Компактный статус для узких колонок недели: цветной кружок с иконкой + слово (переносится).
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { Check, Clock, BellRing, X, Circle } from 'lucide-vue-next'
import type { EventStatus } from '../../api/types'

const props = defineProps<{ status: EventStatus | null }>()
const { t } = useI18n()
const s = computed(() => props.status ?? 'pending')
const icon = computed(() => ({ pending: Circle, reminded: BellRing, done: Check, snoozed: Clock, missed: X })[s.value])
const bg = computed(() => ({ pending: 'bg-surface-2 text-muted', reminded: 'bg-indigo-soft text-primary', done: 'bg-lime text-lime-ink', snoozed: 'bg-amber text-amber-ink', missed: 'bg-coral text-coral-ink' })[s.value])
</script>

<template>
  <span class="inline-flex items-start gap-1 text-caption font-semibold">
    <span :key="s" class="mx-pop grid size-4 shrink-0 place-items-center rounded-full" :class="bg"><component :is="icon" class="size-2.5" :stroke-width="3" aria-hidden="true" /></span>
    <span class="min-w-0 break-words">{{ t(`status.${s}`) }}</span>
  </span>
</template>
