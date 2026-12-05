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
      invert ? 'bg-ink text-on-ink' : tone === 'soft' ? 'bg-indigo-soft text-ink' : tone === 'coral' ? 'bg-coral text-[#111]' : tone === 'lime' ? 'bg-lime text-[#111]' : 'bg-surface text-ink',
    ]"
  >
    <slot />
  </component>
</template>
