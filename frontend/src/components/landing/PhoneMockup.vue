<script setup lang="ts">
// Макет телефона из HTML/CSS. Сам проигрывает сценарий: напоминание → нажали «Готово» → похвала →
// сообщение семье в Telegram. Экран пожилого всегда светлый, поэтому цвета здесь фиксированные.
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { Check, RotateCcw } from 'lucide-vue-next'
const { t, locale } = useI18n()

// 0 — напоминание, 1 — палец нажал, 2 — «готово», 3 — пришло сообщение семье
const phase = ref(0)
const STEPS = [2600, 520, 1500, 3200]
let timer = 0
function next() {
  phase.value = (phase.value + 1) % STEPS.length
  timer = window.setTimeout(next, STEPS[phase.value])
}
onMounted(() => {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) { phase.value = 3; return }
  timer = window.setTimeout(next, STEPS[0])
})
onBeforeUnmount(() => clearTimeout(timer))
</script>

<template>
  <figure class="relative mx-auto w-full max-w-[300px] pb-14 lg:pb-0" :aria-label="t('landing.mock_label')">
    <div class="halo pointer-events-none absolute -inset-8 -z-10 rounded-full" aria-hidden="true" />
    <div class="animate-float rounded-[44px] bg-ink p-2.5 shadow-float">
      <div class="relative h-[424px] overflow-hidden rounded-[36px] text-ink transition-colors duration-500" :class="phase >= 2 ? 'bg-[#D9F2E2]' : 'bg-[#FBF8F2]'" aria-hidden="true">
        <div class="absolute top-2.5 left-1/2 z-10 h-5 w-20 -translate-x-1/2 rounded-full bg-ink" />
        <Transition name="scr" mode="out-in">
          <div v-if="phase < 2" key="remind" class="px-4 pt-9 pb-5">
            <p class="text-center text-[13px] font-semibold text-[#6B6A66]">{{ t('weekday.6') }} · 9:00 · {{ t('part.morning') }}</p>
            <div class="relative mt-4 flex justify-center">
              <span class="ping absolute top-1/2 left-1/2 size-16 rounded-full" /><span class="ping ping-2 absolute top-1/2 left-1/2 size-16 rounded-full" />
              <img src="/icons/pill.webp" alt="" width="72" height="72" class="wiggle relative size-18" />
            </div>
            <p class="mt-3 text-center text-[24px] leading-7 font-bold tracking-tight">{{ t('landing.mock_title') }}</p>
            <p class="mt-2 text-center text-[15px] leading-5 font-medium">{{ t('landing.mock_phrase') }}</p>
            <div class="relative mt-5 flex h-16 items-center gap-3 rounded-full bg-ink px-2 text-white transition-transform duration-200" :class="phase === 1 ? 'scale-95' : ''">
              <span class="grid size-12 place-items-center rounded-full bg-[#C3DD6A] text-ink"><Check class="size-7" :stroke-width="3" /></span>
              <span class="text-[20px] font-bold">{{ t('elder.done') }}</span>
              <span v-if="phase === 1" class="tap absolute top-1/2 left-1/2 size-14 rounded-full bg-white/50" />
            </div>
            <div class="mt-3 flex h-12 items-center justify-center gap-2 rounded-full border-2 border-[#111] bg-white text-[15px] font-bold">
              <RotateCcw class="size-5" :stroke-width="2.5" /> {{ t('elder.again') }}
            </div>
          </div>
          <div v-else key="done" class="flex h-full flex-col items-center justify-center px-4 text-center">
            <span class="grid size-24 animate-bounce-in place-items-center rounded-full bg-[#1E7B45] text-white">
              <svg viewBox="0 0 48 48" class="size-14" fill="none" stroke="currentColor" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"><path class="tick" d="M12 25 l9 9 l16 -19" /></svg>
            </span>
            <p class="mt-5 text-[24px] leading-7 font-bold tracking-tight">{{ t('elder.great', { name: locale === 'kk' || locale === 'ru' ? 'Сәуле апа' : 'Saule apa' }) }}</p>
            <p class="tabular mt-2 text-[15px] font-medium">{{ t('elder.marked_at', { time: '9:02' }) }}</p>
          </div>
        </Transition>
        <span v-for="n in 10" v-show="phase >= 2" :key="n" class="bit" :style="{ left: `${6 + n * 8.5}%`, '--dx': `${(n % 3 - 1) * 26}px`, '--rot': `${n * 97}deg`, animationDelay: `${n * 45}ms`, background: ['#5B5FEF', '#F255C8', '#FFC857', '#18C8F0'][n % 4] }" />
      </div>
    </div>

    <!-- уведомление Telegram -->
    <Transition name="tg">
      <div v-if="phase === 3" class="absolute -bottom-2 left-1/2 w-[92%] -translate-x-1/2 rounded-[20px] bg-white/90 p-3 text-ink shadow-float backdrop-blur-xl lg:-right-20 lg:bottom-16 lg:left-auto lg:w-72 lg:translate-x-0" aria-hidden="true">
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
    </Transition>
  </figure>
</template>

<style scoped>
.halo { background: radial-gradient(closest-side, rgb(132 135 247 / .45), transparent 72%); animation: glow 5s ease-in-out infinite; }
.ping { margin: -32px 0 0 -32px; border: 2px solid rgb(91 95 239 / .5); animation: ripple 2s ease-out infinite; }
.ping-2 { animation-delay: 1s; }
.wiggle { animation: wiggle 2.6s ease-in-out infinite; transform-origin: 50% 80%; }
@keyframes wiggle { 0%, 60%, 100% { transform: rotate(0) } 70% { transform: rotate(-9deg) } 80% { transform: rotate(8deg) } 90% { transform: rotate(-4deg) } }
.tap { margin: -28px 0 0 -28px; animation: ripple 520ms ease-out both; }
.tick { stroke-dasharray: 40; stroke-dashoffset: 40; animation: draw 480ms var(--ease-soft) 260ms forwards; --len: 40; }
.bit { position: absolute; top: 0; width: 7px; height: 11px; border-radius: 2px; animation: fall 1.5s cubic-bezier(.3, .6, .5, 1) both; pointer-events: none; }
@keyframes fall { from { transform: translate3d(0, -20px, 0) rotate(0); opacity: 1 } to { transform: translate3d(var(--dx), 430px, 0) rotate(var(--rot)); opacity: 0 } }
.scr-enter-active { transition: opacity 260ms var(--ease-soft), transform 260ms var(--ease-soft); }
.scr-leave-active { transition: opacity 140ms ease; }
.scr-enter-from { opacity: 0; transform: scale(.94); }
.scr-leave-to { opacity: 0; }
.tg-enter-active { transition: opacity 420ms var(--ease-soft), transform 520ms cubic-bezier(.34, 1.4, .64, 1); }
.tg-leave-active { transition: opacity 240ms ease, transform 240ms ease; }
.tg-enter-from { opacity: 0; transform: translateY(26px) scale(.94); }
.tg-leave-to { opacity: 0; transform: translateY(10px); }
@media (min-width: 1024px) {
  .tg-enter-from { transform: translateX(30px) scale(.94); }
}
</style>
