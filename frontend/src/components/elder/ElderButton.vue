<script setup lang="ts">
// Кнопки пожилого (ТЗ, «Компоненты»): не ниже 72 px, главная 96 px, пилюля,
// подпись жирная, у иконки всегда есть слово. stack — для двух кнопок в ряд:
// иконка над словом, подпись 22 px, переносится по словам, а не по буквам.
import type { Component } from 'vue'

const props = withDefaults(defineProps<{
  variant?: 'ink' | 'outline' | 'white'
  big?: boolean
  stack?: boolean
  icon?: Component
  href?: string
  disabled?: boolean
}>(), { variant: 'outline', big: false, stack: false })
defineEmits<{ click: [MouseEvent] }>()

const cls = {
  ink: 'bg-primary text-on-primary',
  outline: 'bg-surface text-ink shadow-soft border border-line',
  white: 'bg-surface text-ink shadow-soft',
}
const size = () => {
  if (props.big) return 'min-h-24 gap-3 rounded-full px-6 text-elder-button font-bold'
  if (props.stack) return 'min-h-18 flex-col gap-1 rounded-[2rem] px-2 py-2.5 text-[1.375rem] leading-[1.625rem] font-bold'
  return 'min-h-18 gap-3 rounded-full px-5 py-2 text-elder-body leading-[1.75rem] font-bold'
}
</script>

<template>
  <component
    :is="props.href ? 'a' : 'button'"
    :href="props.href"
    :type="props.href ? undefined : 'button'"
    :disabled="props.href ? undefined : props.disabled"
    class="press flex w-full min-w-0 select-none items-center justify-center text-center no-underline disabled:opacity-50"
    :class="[cls[props.variant], size()]"
    @click="$emit('click', $event)"
  >
    <component :is="props.icon" v-if="props.icon" :size="props.stack ? 30 : 32" :stroke-width="2.5" class="shrink-0" aria-hidden="true" />
    <span class="min-w-0"><slot /></span>
  </component>
</template>
