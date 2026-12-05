<script setup lang="ts">
// 3.5 Готово: весь экран лаймовый, похвала по имени. Единственный экран, который уходит сам.
import { Check } from 'lucide-vue-next'
import { useElder } from '../../composables/elder/useElder'
import ElderLayout from './ElderLayout.vue'
import ElderButton from './ElderButton.vue'

defineProps<{ title: string; time: string }>()
defineEmits<{ ok: [] }>()
const { poll, t } = useElder()
</script>

<template>
  <ElderLayout tone="lime">
    <div class="flex flex-1 flex-col items-center justify-center text-center">
      <span class="flex size-30 items-center justify-center rounded-full bg-lime-ink text-white animate-pop" aria-hidden="true">
        <Check :size="72" :stroke-width="3" />
      </span>
      <h1 class="mt-8 text-elder-title tracking-[-0.02em]" role="status">{{ t('elder.great', { name: poll?.elder_name ?? '' }) }}</h1>
      <p class="mt-4 text-elder-phrase">{{ title }}</p>
      <p class="mt-2 text-elder-body tabular">{{ t('elder.marked_at', { time }) }}</p>
    </div>

    <template #actions>
      <ElderButton variant="white" @click="$emit('ok')">{{ t('common.ok') }}</ElderButton>
    </template>
  </ElderLayout>
</template>
