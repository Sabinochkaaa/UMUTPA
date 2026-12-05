<script setup lang="ts">
// «Интернет жоқ»: маленькая серая пилюля сверху, без тревожных окон (Структура, 3.9).
import { WifiOff } from 'lucide-vue-next'
defineProps<{ label: string }>()
</script>

<template>
  <div class="mx-fade flex justify-center pb-3">
    <div role="status" class="flex items-center gap-2 rounded-full bg-surface px-4 shadow-soft py-1 text-[1.375rem] leading-8 font-semibold text-ink">
      <WifiOff :size="22" :stroke-width="2.5" aria-hidden="true" />
      <span>{{ label }}</span>
    </div>
  </div>
</template>
