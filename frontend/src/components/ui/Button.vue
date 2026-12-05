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
    class="press btn inline-flex items-center justify-center gap-2 rounded-full font-semibold select-none disabled:opacity-45"
    :class="[
      size === 'md' ? 'min-h-14 px-6 text-body' : 'min-h-12 px-5 text-small',
      block && 'w-full',
      variant === 'primary' && 'btn-primary bg-primary text-on-primary shadow-[0_6px_16px_-6px_rgb(91_95_239/0.5)]',
      variant === 'secondary' && 'btn-soft bg-indigo-soft text-primary',
      variant === 'ghost' && 'text-ink hover:bg-surface-2',
      variant === 'lime' && 'btn-soft bg-lime text-lime-ink',
      variant === 'white' && 'btn-white bg-white text-ink shadow-soft',
      variant === 'danger' && 'btn-soft bg-coral text-coral-ink',
    ]"
  >
    <Loader2 v-if="loading" class="size-5 animate-spin" aria-hidden="true" />
    <slot />
  </button>
</template>
