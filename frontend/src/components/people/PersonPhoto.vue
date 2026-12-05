<script setup lang="ts">
// Фото-вырезка с мягким свечением: размытая копия позади, прозрачность 40% (ТЗ, «Иконки и изображения»).
defineProps<{ src: string | null; name: string; rounded?: string }>()
</script>

<template>
  <div class="relative aspect-square w-full">
    <template v-if="src">
      <img :src="src" alt="" aria-hidden="true" class="absolute inset-2 size-[calc(100%-1rem)] scale-105 object-cover opacity-40 blur-xl" :class="rounded ?? 'rounded-tile'" />
      <img :src="src" :alt="name" loading="lazy" decoding="async" class="relative size-full object-cover" :class="rounded ?? 'rounded-tile'" />
    </template>
    <div v-else class="relative grid size-full place-items-center bg-surface-2 text-[3rem] font-extrabold text-muted" :class="rounded ?? 'rounded-tile'" aria-hidden="true">
      {{ name.trim().charAt(0).toUpperCase() || '?' }}
    </div>
  </div>
</template>
