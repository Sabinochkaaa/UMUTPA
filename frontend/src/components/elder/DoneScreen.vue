<script setup lang="ts">
// 3.5 Готово: весь экран лаймовый, похвала по имени. Единственный экран, который уходит сам.
import { useElder } from '../../composables/elder/useElder'
import ElderLayout from './ElderLayout.vue'
import ElderButton from './ElderButton.vue'

defineProps<{ title: string; time: string }>()
defineEmits<{ ok: [] }>()
const { poll, t } = useElder()

// Конфетти — только украшение: 14 бумажек, чистый CSS, без звука и без влияния на кнопки.
const colors = ['#5B5FEF', '#8487F7', '#1E7B45', '#F5B93A', '#E5484D', '#FFFFFF']
const confetti = Array.from({ length: 14 }, (_, i) => ({
  left: `${4 + ((i * 37) % 92)}%`,
  background: colors[i % colors.length],
  '--dx': `${((i * 53) % 120) - 60}px`,
  '--rot': `${360 + ((i * 97) % 540)}deg`,
  '--dl': `${150 + ((i * 61) % 500)}ms`,
  animationDuration: `${2200 + ((i * 131) % 1100)}ms`,
}))
</script>

<template>
  <ElderLayout tone="lime">
    <div class="confetti" aria-hidden="true"><span v-for="(c, i) in confetti" :key="i" :style="c" /></div>
    <div class="flex flex-1 flex-col items-center justify-center text-center">
      <span class="check-circle flex size-30 items-center justify-center rounded-full bg-lime-ink text-white shadow-[0_0_0_12px_rgb(30_123_69/0.12)]" aria-hidden="true">
        <svg viewBox="0 0 24 24" width="72" height="72" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">
          <path class="check-draw" d="M20 6 9 17l-5-5" style="--len: 23" />
        </svg>
      </span>
      <h1 class="mx-rise mt-8 text-elder-title tracking-[-0.02em] [--d:250ms]" role="status">{{ t('elder.great', { name: poll?.elder_name ?? '' }) }}</h1>
      <p class="mx-rise mt-4 text-elder-phrase [--d:330ms]">{{ title }}</p>
      <p class="mx-rise mt-2 text-elder-body tabular [--d:400ms]">{{ t('elder.marked_at', { time }) }}</p>
    </div>

    <template #actions>
      <ElderButton variant="white" @click="$emit('ok')">{{ t('common.ok') }}</ElderButton>
    </template>
  </ElderLayout>
</template>
