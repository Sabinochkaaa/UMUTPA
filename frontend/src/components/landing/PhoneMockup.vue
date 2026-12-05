<script setup lang="ts">
// Макет телефона из HTML/CSS: экран пожилого в состоянии «Напоминание» + карточка уведомления Telegram поверх.
// Экран пожилого всегда светлый, поэтому цвета здесь фиксированные.
import { useI18n } from 'vue-i18n'
import { Check, RotateCcw } from 'lucide-vue-next'
const { t } = useI18n()
</script>

<template>
  <figure class="relative mx-auto w-full max-w-[300px] pb-14 lg:pb-0" :aria-label="t('landing.mock_label')">
    <div class="rounded-[44px] bg-[#111] p-2.5 shadow-float">
      <div class="relative overflow-hidden rounded-[36px] bg-[#FBF8F2] px-4 pt-9 pb-5 text-[#111]" aria-hidden="true">
        <div class="absolute top-2.5 left-1/2 h-5 w-20 -translate-x-1/2 rounded-full bg-[#111]" />
        <p class="text-center text-[13px] font-semibold text-[#6B6A66]">{{ t('weekday.6') }} · 9:00 · {{ t('part.morning') }}</p>
        <div class="mt-4 flex justify-center"><img src="/icons/pill.webp" alt="" width="72" height="72" class="size-18" /></div>
        <p class="mt-3 text-center text-[24px] leading-7 font-extrabold tracking-tight">{{ t('landing.mock_title') }}</p>
        <p class="mt-2 text-center text-[15px] leading-5 font-medium">{{ t('landing.mock_phrase') }}</p>
        <div class="mt-5 flex h-16 items-center gap-3 rounded-full bg-[#111] px-2 text-white">
          <span class="grid size-12 place-items-center rounded-full bg-[#C3DD6A] text-[#111]"><Check class="size-7" :stroke-width="3" /></span>
          <span class="text-[20px] font-bold">{{ t('elder.done') }}</span>
        </div>
        <div class="mt-3 flex h-12 items-center justify-center gap-2 rounded-full border-2 border-[#111] bg-white text-[15px] font-bold">
          <RotateCcw class="size-5" :stroke-width="2.5" /> {{ t('elder.again') }}
        </div>
      </div>
    </div>

    <!-- уведомление Telegram -->
    <div class="absolute -bottom-2 left-1/2 w-[92%] -translate-x-1/2 rounded-[20px] bg-white/90 p-3 text-[#111] shadow-float backdrop-blur-xl lg:-right-20 lg:bottom-16 lg:left-auto lg:w-72 lg:translate-x-0" aria-hidden="true">
      <div class="flex items-center gap-2">
        <img src="/app-icon-192.png" alt="" width="28" height="28" class="size-7 rounded-lg" />
        <span class="text-[13px] font-bold">Umutpa</span>
        <span class="ml-auto text-[12px] text-[#6B6A66]">Telegram · 21:15</span>
      </div>
      <p class="mt-2 text-[14px] leading-5">{{ t('landing.tg_text') }}</p>
      <div class="mt-2 grid grid-cols-2 gap-1.5 text-[12px] font-semibold">
        <span class="rounded-full bg-[#ECEBE6] py-1.5 text-center">{{ t('action.ill_call') }}</span>
        <span class="rounded-full bg-[#ECEBE6] py-1.5 text-center">{{ t('action.already_done') }}</span>
      </div>
    </div>
  </figure>
</template>
