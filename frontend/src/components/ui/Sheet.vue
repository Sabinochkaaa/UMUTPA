<script setup lang="ts">
// Нижний лист: радиус 32 сверху, ручка 36×4, до 90% высоты. Закрывается кнопкой «Закрыть».
import { useI18n } from 'vue-i18n'
import { X } from 'lucide-vue-next'
const open = defineModel<boolean>({ required: true })
defineProps<{ title?: string }>()
const { t } = useI18n()
</script>

<template>
  <Teleport to="body">
    <Transition name="sheet-fade">
      <div v-if="open" class="fixed inset-0 z-50 flex items-end justify-center bg-ink/45 backdrop-blur-[2px]" @click.self="open = false">
        <div role="dialog" aria-modal="true" :aria-label="title" class="animate-sheet-up safe-b max-h-[90dvh] w-full max-w-lg overflow-y-auto rounded-t-sheet bg-surface px-5 pt-3 pb-6 shadow-float">
          <div class="mx-auto mb-3 h-1 w-9 rounded-full bg-line" aria-hidden="true" />
          <div class="mb-4 flex items-center justify-between gap-3">
            <h2 class="text-h2">{{ title }}</h2>
            <button type="button" class="press grid size-12 place-items-center rounded-full bg-surface-2 transition-colors hover:bg-line" :aria-label="t('common.close')" @click="open = false">
              <X class="size-5" />
            </button>
          </div>
          <slot />
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
