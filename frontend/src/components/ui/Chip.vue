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
    class="press inline-flex h-10 shrink-0 items-center gap-1.5 rounded-full px-4 text-small font-medium whitespace-nowrap"
    :class="active ? 'bg-primary text-on-primary' : tone === 'lime' ? 'bg-lime text-lime-ink' : tone === 'soft' ? 'bg-surface text-ink border border-line' : 'bg-surface text-muted'"
    @click="haptic.select(); emit('click')"
  >
    <slot />
  </button>
</template>
