<script setup lang="ts">
// Скелетоны в форме карточек (surface-2, мягкое мерцание). Спиннер на весь экран не показываем.
withDefaults(defineProps<{ rows?: number; h?: string }>(), { rows: 3, h: 'h-24' })
</script>

<template>
  <div class="space-y-3" aria-busy="true">
    <div v-for="i in rows" :key="i" class="animate-shimmer rounded-card bg-surface-2" :class="h" />
  </div>
</template>
