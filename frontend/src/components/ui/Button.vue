<script setup lang="ts">
// Главная: 56 px, пилюля, ink, 17/600, во всю ширину. Вторичная: surface + граница 1.5 px line.
import { Loader2 } from 'lucide-vue-next'
withDefaults(defineProps<{
  variant?: 'primary' | 'secondary' | 'ghost' | 'lime' | 'danger' | 'white'
  size?: 'md' | 'sm'
  block?: boolean
  loading?: boolean
  disabled?: boolean
  type?: 'button' | 'submit'
}>(), { variant: 'primary', size: 'md', block: false, type: 'button' })
</script>

<template>
  <button
    :type="type"
    :disabled="disabled || loading"
    class="press inline-flex items-center justify-center gap-2 rounded-full font-semibold select-none disabled:opacity-45"
    :class="[
      size === 'md' ? 'min-h-14 px-6 text-body' : 'min-h-12 px-5 text-small',
      block && 'w-full',
      variant === 'primary' && 'bg-ink text-on-ink',
      variant === 'secondary' && 'bg-surface text-ink border-[1.5px] border-line',
      variant === 'ghost' && 'text-ink hover:bg-surface-2',
      variant === 'lime' && 'bg-lime text-[#111]',
      variant === 'white' && 'bg-white text-[#111]',
      variant === 'danger' && 'bg-surface text-coral-ink border-[1.5px] border-line',
    ]"
  >
    <Loader2 v-if="loading" class="size-5 animate-spin" aria-hidden="true" />
    <slot />
  </button>
</template>
