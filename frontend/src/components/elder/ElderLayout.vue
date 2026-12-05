<script setup lang="ts">
// Колонка пожилого: до 480 px по центру, поля 24 px, на всю высоту экрана.
// Верх для чтения, кнопки в слоте actions прижаты к низу (зона большого пальца),
// поэтому между состояниями они стоят на одних и тех же местах.
import { useElder } from '../../composables/elder/useElder'
import OfflinePill from './OfflinePill.vue'

defineProps<{ tone?: 'elder' | 'lime' }>()
const { offline, t } = useElder()
</script>

<template>
  <div class="min-h-dvh overflow-x-hidden transition-colors duration-250 ease-soft" :class="tone === 'lime' ? 'bg-lime' : 'bg-elder'">
    <div class="mx-auto flex min-h-dvh w-full max-w-[480px] flex-col px-6 text-ink">
      <div class="safe-t" />
      <div class="pt-4"><OfflinePill v-if="offline" :label="t('elder.no_internet')" /></div>
      <main class="flex min-w-0 flex-1 flex-col pt-2">
        <slot />
      </main>
      <div v-if="$slots.actions" class="flex flex-col gap-4 pt-6 pb-6">
        <slot name="actions" />
      </div>
      <div class="safe-b" />
    </div>
  </div>
</template>
