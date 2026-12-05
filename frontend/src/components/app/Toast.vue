<script setup lang="ts">
// Пилюля сверху экрана: «Сақталды», «Еске салу жіберілді». Не перекрывает кнопки снизу.
import { Check } from 'lucide-vue-next'
import { useToast } from './useToast'
const { text } = useToast()
</script>

<template>
  <Teleport to="body">
    <div class="safe-t pointer-events-none fixed inset-x-0 top-0 z-50 flex justify-center px-5 pt-3" aria-live="polite">
      <Transition enter-from-class="opacity-0 -translate-y-3 scale-95" leave-to-class="opacity-0 -translate-y-2" enter-active-class="transition duration-300 ease-soft" leave-active-class="transition duration-200 ease-soft">
        <div v-if="text" class="flex min-h-12 items-center gap-2 rounded-full bg-primary px-5 text-small font-semibold text-on-primary shadow-float" role="status">
          <span class="grid size-6 place-items-center rounded-full bg-lime text-ink"><Check class="mx-tick size-4 [animation-delay:120ms]" :stroke-width="3" aria-hidden="true" /></span>
          {{ text }}
        </div>
      </Transition>
    </div>
  </Teleport>
</template>
