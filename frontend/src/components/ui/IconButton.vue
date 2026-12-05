<script setup lang="ts">
// Круг 48 px, белый (в тёмной surface-2), иконка 22 px. Счётчик: кружок 20 px coral.
defineProps<{ label: string; count?: number; tone?: 'surface' | 'glass' | 'ink' }>()
</script>

<template>
  <button
    type="button"
    :aria-label="label"
    :title="label"
    class="press relative grid size-12 shrink-0 place-items-center rounded-full"
    :class="tone === 'glass' ? 'bg-white/20 text-white' : tone === 'ink' ? 'bg-ink text-on-ink' : 'bg-surface dark:bg-surface-2 text-ink'"
  >
    <slot />
    <span v-if="count" class="absolute -right-0.5 -top-0.5 grid size-5 place-items-center rounded-full bg-coral text-caption font-bold text-[#111]">{{ count }}</span>
  </button>
</template>
