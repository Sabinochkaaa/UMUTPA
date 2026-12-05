<script setup lang="ts">
// Круг 48 px, белый (в тёмной surface-2), иконка 22 px. Счётчик: кружок 20 px coral.
defineProps<{ label: string; count?: number; tone?: 'surface' | 'glass' | 'ink' }>()
</script>

<template>
  <button
    type="button"
    :aria-label="label"
    :title="label"
    class="press btn relative grid size-12 shrink-0 place-items-center rounded-full"
    :class="tone === 'glass' ? 'bg-white/20 text-white' : tone === 'ink' ? 'bg-primary text-on-primary' : 'bg-surface text-ink'"
  >
    <slot />
    <span v-if="count" class="absolute -right-0.5 -top-0.5 grid size-5 place-items-center rounded-full bg-coral-strong text-caption font-bold text-white">{{ count }}</span>
  </button>
</template>
