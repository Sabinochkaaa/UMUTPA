<script setup lang="ts">
// Мокап телефона (картинка /hero-mockup.webp) и поверх него уведомление семье в Telegram.
import { useI18n } from 'vue-i18n'
const { t } = useI18n()
</script>

<template>
  <figure class="relative mx-auto w-full max-w-[420px] pb-16 lg:pb-0" :aria-label="t('landing.mock_label')">
    <div class="halo pointer-events-none absolute inset-0 -z-10 rounded-full" aria-hidden="true" />
    <img
      src="/hero-mockup.webp"
      alt=""
      width="730"
      height="900"
      fetchpriority="high"
      class="animate-float relative w-full drop-shadow-[0_30px_40px_rgb(30_30_60/0.18)]"
    />

    <!-- уведомление Telegram -->
    <div class="tg absolute -bottom-1 left-1/2 w-[92%] -translate-x-1/2 rounded-[20px] bg-white/90 p-3 text-ink shadow-float backdrop-blur-xl lg:right-[-3rem] lg:bottom-24 lg:left-auto lg:w-72 lg:translate-x-0" aria-hidden="true">
      <div class="flex items-center gap-2">
        <img src="/app-icon-192.png" alt="" width="28" height="28" class="size-7 rounded-lg" />
        <span class="text-[13px] font-bold">Umutpa</span>
        <span class="ml-auto text-[12px] text-[#6B6A66]">Telegram · 9:02</span>
      </div>
      <p class="mt-2 text-[14px] leading-5">{{ t('scene.tg_done') }}</p>
      <div class="mt-2 grid grid-cols-2 gap-1.5 text-[12px] font-semibold">
        <span class="rounded-full bg-[#ECEBE6] py-1.5 text-center">{{ t('scene.tg_thanks') }}</span>
        <span class="rounded-full bg-[#ECEBE6] py-1.5 text-center">{{ t('scene.tg_open') }}</span>
      </div>
    </div>
  </figure>
</template>

<style scoped>
.halo { background: radial-gradient(closest-side, rgb(132 135 247 / .45), transparent 72%); animation: glow 5s ease-in-out infinite; }
/* уведомление «прилетает» после появления телефона */
.tg { animation: tg-in 620ms cubic-bezier(.34, 1.4, .64, 1) 900ms both; }
/* через transform: свойство translate занято классами Tailwind (центрирование на телефоне) */
@keyframes tg-in { from { opacity: 0; transform: translateY(26px) scale(.94); } to { opacity: 1; transform: none; } }
@media (prefers-reduced-motion: reduce) { .tg { animation: none; } }
</style>
