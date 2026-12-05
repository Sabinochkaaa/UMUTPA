<script setup lang="ts">
// 3.1 Старт: показывается при каждом открытии. Касание разблокирует звук и Wake Lock.
import { computed } from 'vue'
import { useClock } from '../../composables/elder/useClock'
import { useElder } from '../../composables/elder/useElder'
import ElderLayout from './ElderLayout.vue'
import ElderButton from './ElderButton.vue'

defineEmits<{ start: [] }>()
const { poll, t, dateLine, greeting } = useElder()
const now = useClock(30_000)
const name = computed(() => poll.value?.elder_name ?? '')
</script>

<template>
  <ElderLayout>
    <template #hero>
      <h1 class="text-elder-title tracking-[-0.02em]">
        <span class="font-medium">{{ greeting(now) }},</span><br />
        <span class="font-bold">{{ name }}!</span>
      </h1>
      <p class="mt-3 text-elder-body text-white/85">{{ dateLine(now) }}</p>
    </template>

    <div class="relative mb-2 flex min-h-44 flex-1 items-center justify-center overflow-hidden rounded-card bg-surface shadow-soft" aria-hidden="true">
      <span class="absolute size-52 animate-glow rounded-full bg-amber blur-2xl" />
      <img src="/icons/sun.webp" alt="" width="144" height="144" class="sun-float relative size-36 select-none" draggable="false" />
    </div>

    <template #actions>
      <!-- мягкое «дыхание» подложки; сама кнопка неподвижна -->
      <div class="breathe rounded-full">
        <ElderButton variant="ink" big @click="$emit('start')">{{ t('elder.start') }}</ElderButton>
      </div>
      <p class="-mt-1 text-[1.375rem] leading-7 font-medium text-muted">{{ t('elder.start_hint') }}</p>
    </template>
  </ElderLayout>
</template>
