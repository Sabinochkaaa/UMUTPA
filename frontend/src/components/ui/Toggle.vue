<script setup lang="ts">
// 51×31: включён ink, выключен surface-2. Подпись слева, пояснение под ней.
import { haptic } from '../../composables/useTelegram'
const model = defineModel<boolean>({ required: true })
defineProps<{ label: string; hint?: string }>()
</script>

<template>
  <label class="flex min-h-12 cursor-pointer items-center justify-between gap-4 py-2">
    <span>
      <span class="block text-body font-medium">{{ label }}</span>
      <span v-if="hint" class="block text-small text-muted">{{ hint }}</span>
    </span>
    <span class="relative inline-flex h-[31px] w-[51px] shrink-0 items-center rounded-full transition-colors duration-300 ease-soft has-[:focus-visible]:outline-3 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-indigo" :class="model ? 'bg-primary' : 'bg-surface-2 border border-line'">
      <input v-model="model" type="checkbox" role="switch" class="peer absolute inset-0 opacity-0" @change="haptic.select()" />
      <span class="absolute size-[27px] rounded-full shadow transition-[transform,width] duration-300 ease-[cubic-bezier(0.34,1.4,0.64,1)] peer-active:w-[31px]" :class="model ? 'translate-x-[22px] bg-on-ink peer-active:translate-x-[18px]' : 'translate-x-[2px] bg-white'" />
    </span>
  </label>
</template>
