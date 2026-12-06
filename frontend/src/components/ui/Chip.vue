<script setup lang="ts">
// 40 px, пилюля. Неактивный белый с серым текстом, активный индиго.
import { haptic } from '../../composables/useTelegram'
defineProps<{ active?: boolean; tone?: 'default' | 'lime' | 'soft' }>()
const emit = defineEmits<{ click: [] }>()
</script>

<template>
  <button
    type="button"
    :aria-pressed="active"
    class="press btn inline-flex h-10 shrink-0 items-center gap-1.5 rounded-full px-4 text-small font-medium whitespace-nowrap"
    :class="active ? 'chip-on mx-pop bg-primary text-on-primary shadow-[0_6px_14px_-8px_rgb(91_95_239/0.7)]' : tone === 'lime' ? 'bg-lime text-lime-ink' : tone === 'soft' ? 'bg-surface text-ink border border-line' : 'bg-surface text-muted hover:text-ink'"
    @click="haptic.select(); emit('click')"
  >
    <slot />
  </button>
</template>
