<script setup lang="ts">
// Экран успеха (референс BIORG «Order Placed»): галочка в круге 88 px, h1, одна строка, мягкий градиент.
import { Check } from 'lucide-vue-next'
defineProps<{ title: string; text?: string }>()
</script>

<template>
  <section class="relative flex min-h-[70dvh] flex-col items-center justify-center overflow-hidden rounded-sheet bg-surface px-6 py-12 text-center">
    <div class="blob-bg pointer-events-none absolute inset-x-0 bottom-0 h-1/2 opacity-80" aria-hidden="true" />
    <div class="animate-pop relative grid size-22 place-items-center rounded-full bg-lime">
      <Check class="size-11 text-[#111]" :stroke-width="3" />
    </div>
    <h1 class="relative mt-6 text-h1">{{ title }}</h1>
    <p v-if="text" class="relative mt-3 text-body text-muted">{{ text }}</p>
    <div class="relative mt-8 w-full max-w-sm space-y-3"><slot /></div>
  </section>
</template>
