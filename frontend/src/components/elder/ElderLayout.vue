<script setup lang="ts">
// Колонка пожилого: до 480 px по центру, поля 24 px, на всю высоту экрана.
// Стиль как в кабинете родственника: индиго-шапка (слот hero, белый текст), под ней
// светлый лист с белыми карточками. Кнопки в слоте actions прижаты к низу (зона большого пальца),
// поэтому между состояниями они стоят на одних и тех же местах.
import { useElder } from '../../composables/elder/useElder'
import OfflinePill from './OfflinePill.vue'

defineProps<{ tone?: 'elder' | 'lime' }>()
const { offline, t } = useElder()
</script>

<template>
  <div class="relative flex min-h-dvh flex-col overflow-x-hidden transition-colors duration-250 ease-soft" :class="tone === 'lime' ? 'bg-lime' : 'bg-canvas'">
    <div v-if="tone !== 'lime' && !$slots.hero" class="blob-bg pointer-events-none absolute inset-x-0 top-0 h-72 opacity-80" aria-hidden="true" />
    <header v-if="$slots.hero" class="header-gradient text-white">
      <div class="mx-auto w-full max-w-[480px] px-6 pb-10">
        <div class="safe-t" />
        <div class="pt-6"><OfflinePill v-if="offline" :label="t('elder.no_internet')" /></div>
        <slot name="hero" />
      </div>
    </header>
    <div class="relative flex flex-1 flex-col" :class="$slots.hero ? '-mt-6 rounded-t-sheet bg-canvas' : ''">
      <div class="mx-auto flex w-full max-w-[480px] flex-1 flex-col px-6 text-ink">
        <template v-if="!$slots.hero">
          <div class="safe-t" />
          <div class="pt-4"><OfflinePill v-if="offline" :label="t('elder.no_internet')" /></div>
        </template>
        <main class="flex min-w-0 flex-1 flex-col" :class="$slots.hero ? 'pt-6' : 'pt-2'">
          <slot />
        </main>
        <div v-if="$slots.actions" class="flex flex-col gap-4 pt-6 pb-6">
          <slot name="actions" />
        </div>
        <div class="safe-b" />
      </div>
    </div>
  </div>
</template>
