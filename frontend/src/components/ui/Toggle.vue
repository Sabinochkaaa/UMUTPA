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
    <span class="relative inline-flex h-[31px] w-[51px] shrink-0 items-center rounded-full transition-colors duration-200" :class="model ? 'bg-primary' : 'bg-surface-2 border border-line'">
      <input v-model="model" type="checkbox" role="switch" class="peer absolute inset-0 opacity-0" @change="haptic.select()" />
      <span class="absolute size-[27px] rounded-full shadow transition-transform duration-200 ease-soft" :class="model ? 'translate-x-[22px] bg-on-ink' : 'translate-x-[2px] bg-white'" />
    </span>
  </label>
</template>
