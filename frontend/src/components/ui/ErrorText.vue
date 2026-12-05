<script setup lang="ts">
// Ошибка всегда словами и с выходом.
defineProps<{ text: string | null | undefined }>()
</script>

<template>
  <p v-if="text" role="alert" class="mx-fade mt-3 text-small font-medium text-coral-ink">{{ text }}</p>
</template>
