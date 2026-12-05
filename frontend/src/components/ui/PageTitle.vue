<script setup lang="ts">
defineProps<{ title: string; subtitle?: string }>()
</script>

<template>
  <header class="mb-6">
    <h1 class="text-display">{{ title }}</h1>
    <p v-if="subtitle" class="mt-2 text-body text-muted">{{ subtitle }}</p>
  </header>
</template>
