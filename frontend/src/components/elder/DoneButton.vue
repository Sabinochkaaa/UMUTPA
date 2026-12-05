<script setup lang="ts">
// «Дайын» / «Готово»: во всю ширину, 96 px, индиго, слева светлый круг 56 px с галочкой.
// Пока ждём ответа, вокруг кнопки раз в 2 секунды расходится кольцо.
import { Check } from 'lucide-vue-next'
defineProps<{ label: string; pulse?: boolean }>()
defineEmits<{ click: [] }>()
</script>

<template>
  <button
    type="button"
    class="press relative flex min-h-24 w-full select-none items-center gap-4 rounded-full bg-primary py-5 pl-5 pr-8 text-on-primary"
    :class="pulse ? 'animate-ring' : ''"
    @click="$emit('click')"
  >
    <span class="flex size-14 shrink-0 items-center justify-center rounded-full bg-white/20 text-white">
      <Check :size="36" :stroke-width="3" aria-hidden="true" />
    </span>
    <span class="flex-1 text-center text-elder-button font-bold">{{ label }}</span>
    <!-- пустое место справа уравновешивает круг слева, слово стоит по центру -->
    <span class="w-6 shrink-0" aria-hidden="true" />
  </button>
</template>
