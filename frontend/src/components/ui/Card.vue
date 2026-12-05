<script setup lang="ts">
// surface, радиус 28, отступ 20. invert — карточка «Следующее» (фон ink).
defineProps<{ invert?: boolean; tone?: 'surface' | 'soft' | 'coral' | 'lime'; as?: string; pad?: boolean }>()
</script>

<template>
  <component
    :is="as ?? 'div'"
    class="rounded-card"
    :class="[
      pad === false ? '' : 'p-5',
      invert ? 'bg-primary text-on-primary' : tone === 'soft' ? 'bg-indigo-soft text-ink' : tone === 'coral' ? 'bg-coral text-ink' : tone === 'lime' ? 'bg-lime text-ink' : 'bg-surface text-ink shadow-soft',
    ]"
  >
    <slot />
  </component>
</template>
