<script setup lang="ts">
// 3.4 Слушаю / Секунду: большой индиго-круг 160 px, волны по громкости голоса.
import { computed } from 'vue'
import { useMediaQuery } from '@vueuse/core'
import { Mic, X } from 'lucide-vue-next'
import { useElder } from '../../composables/elder/useElder'
import ElderLayout from './ElderLayout.vue'
import ElderButton from './ElderButton.vue'

const props = defineProps<{ mode: 'listening' | 'processing'; level?: number }>()
defineEmits<{ cancel: [] }>()
const { t } = useElder()
const reduced = useMediaQuery('(prefers-reduced-motion: reduce)')
const lv = computed(() => (props.mode === 'listening' ? Math.min(1, props.level ?? 0) : 0))
// при reduce-motion волны не растут, а только проявляются
const wave = (k: number) => (reduced.value
  ? { opacity: 0.15 + lv.value * 0.35 * k }
  : { transform: `scale(${1 + lv.value * 0.35 * k})`, opacity: 0.18 + lv.value * 0.2 })
</script>

<template>
  <ElderLayout>
    <div class="flex flex-1 flex-col items-center justify-center text-center">
      <div class="relative flex size-64 items-center justify-center" aria-hidden="true">
        <span class="absolute size-64 rounded-full bg-primary-2 transition-[transform,opacity] duration-150" :style="wave(2)" />
        <span class="absolute size-52 rounded-full bg-indigo transition-[transform,opacity] duration-150" :style="wave(1)" />
        <span class="relative flex size-40 items-center justify-center rounded-full header-gradient text-white shadow-float" :class="mode === 'processing' ? 'animate-shimmer' : ''">
          <Mic :size="64" :stroke-width="2.5" />
        </span>
      </div>
      <h1 class="mt-8 text-elder-title tracking-[-0.02em]" role="status">
        {{ mode === 'listening' ? t('elder.listening') : t('elder.processing') }}
      </h1>
      <p v-if="mode === 'listening'" class="mt-4 text-elder-body">{{ t('elder.say_hint') }}</p>
      <div v-if="mode === 'listening'" class="sound-bars mt-6" aria-hidden="true"><span v-for="b in 5" :key="b" /></div>
    </div>

    <template #actions>
      <ElderButton :icon="X" :disabled="mode === 'processing'" @click="$emit('cancel')">{{ t('common.cancel') }}</ElderButton>
    </template>
  </ElderLayout>
</template>
