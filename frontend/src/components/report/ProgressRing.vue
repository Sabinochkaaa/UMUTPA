<script setup lang="ts">
// Кольцо прогресса lime: done / total.
import { computed } from 'vue'
const props = defineProps<{ done: number; total: number; size?: number }>()
const R = 42
const C = 2 * Math.PI * R
const frac = computed(() => (props.total ? Math.min(1, props.done / props.total) : 0))
</script>

<template>
  <svg :width="size ?? 112" :height="size ?? 112" viewBox="0 0 100 100" aria-hidden="true" class="shrink-0 -rotate-90">
    <circle cx="50" cy="50" :r="R" fill="none" class="stroke-surface-2" stroke-width="12" />
    <circle cx="50" cy="50" :r="R" fill="none" class="ring-draw stroke-lime transition-[stroke-dashoffset] duration-500 ease-soft" :style="{ '--ring-len': C }" stroke-width="12" stroke-linecap="round"
      :stroke-dasharray="C" :stroke-dashoffset="C * (1 - frac)" :opacity="frac === 0 ? 0 : 1" />
  </svg>
</template>
