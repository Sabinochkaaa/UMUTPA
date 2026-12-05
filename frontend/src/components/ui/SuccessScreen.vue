<script setup lang="ts">
// Экран успеха (референс BIORG «Order Placed»): галочка в круге 88 px, h1, одна строка, мягкий градиент.
import { Check } from 'lucide-vue-next'
defineProps<{ title: string; text?: string }>()
</script>

<template>
  <section class="relative flex min-h-[70dvh] flex-col items-center justify-center overflow-hidden rounded-sheet bg-surface shadow-soft px-6 py-12 text-center">
    <div class="blob-bg pointer-events-none absolute inset-x-0 bottom-0 h-1/2 opacity-80" aria-hidden="true" />
    <div class="check-circle relative grid size-22 place-items-center rounded-full bg-lime shadow-[0_0_0_10px_rgb(217_242_226/0.45)]">
      <Check class="mx-tick size-11 text-ink [animation-delay:200ms]" :stroke-width="3" />
    </div>
    <h1 class="mx-rise relative mt-6 text-h1 [--d:120ms]">{{ title }}</h1>
    <p v-if="text" class="mx-rise relative mt-3 text-body text-muted [--d:180ms]">{{ text }}</p>
    <div class="mx-rise relative mt-8 w-full max-w-sm space-y-3 [--d:240ms]"><slot /></div>
  </section>
</template>
