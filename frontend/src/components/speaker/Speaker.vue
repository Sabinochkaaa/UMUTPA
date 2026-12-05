<script setup lang="ts">
// Колонка Umutpa: цилиндр с кольцом подсветки сверху и выходом звука по кругу снизу.
// Кольцо показывает состояние: ждёт, слушает, думает, говорит. Чистый SVG, без картинок.
import { useId } from 'vue'

export type SpeakerState = 'idle' | 'listening' | 'thinking' | 'speaking'
withDefaults(defineProps<{ state?: SpeakerState; dark?: boolean }>(), { state: 'idle', dark: false })
const id = useId()
</script>

<template>
  <div class="spk" :class="[`is-${state}`, dark ? 'on-dark' : '']" aria-hidden="true">
    <svg viewBox="0 0 240 296" class="block h-full w-full overflow-visible">
      <defs>
        <linearGradient :id="`${id}fab`" x1="0" x2="1" y1="0" y2="0">
          <stop offset="0" stop-color="#9EA2AE" /><stop offset=".18" stop-color="#D5D7DE" />
          <stop offset=".42" stop-color="#F4F5F8" /><stop offset=".72" stop-color="#C9CCD4" /><stop offset="1" stop-color="#8E929F" />
        </linearGradient>
        <pattern :id="`${id}dots`" width="4" height="4" patternUnits="userSpaceOnUse">
          <circle cx="1" cy="1" r=".7" fill="#5A5E6C" opacity=".38" /><circle cx="3" cy="3" r=".7" fill="#5A5E6C" opacity=".38" />
        </pattern>
        <linearGradient :id="`${id}rim`" x1="0" x2="1" y1="0" y2="0">
          <stop offset="0" stop-color="#15161D" /><stop offset=".4" stop-color="#3A3D4B" /><stop offset="1" stop-color="#15161D" />
        </linearGradient>
        <radialGradient :id="`${id}top`" cx=".45" cy=".35" r=".8">
          <stop offset="0" stop-color="#3B3E4D" /><stop offset="1" stop-color="#1B1C25" />
        </radialGradient>
        <linearGradient :id="`${id}ring`" x1="0" x2="1" y1="0" y2="0">
          <stop offset="0" class="c1" /><stop offset=".5" class="c2" /><stop offset="1" class="c3" />
          <animateTransform attributeName="gradientTransform" type="rotate" from="0 .5 .5" to="360 .5 .5" dur="4s" repeatCount="indefinite" />
        </linearGradient>
        <filter :id="`${id}blur`" x="-50%" y="-150%" width="200%" height="400%"><feGaussianBlur stdDeviation="5" /></filter>
        <radialGradient :id="`${id}sh`"><stop offset="0" stop-color="#1C1E2B" stop-opacity=".35" /><stop offset="1" stop-color="#1C1E2B" stop-opacity="0" /></radialGradient>
      </defs>

      <!-- тень и отсвет кольца на столе -->
      <ellipse cx="120" cy="268" rx="112" ry="22" :fill="`url(#${id}sh)`" />
      <ellipse class="floor" cx="120" cy="268" rx="96" ry="16" :fill="`url(#${id}ring)`" :filter="`url(#${id}blur)`" />

      <!-- звук выходит по кругу снизу -->
      <g class="waves" fill="none" stroke-linecap="round" stroke-width="3">
        <path class="w w1" d="M20 226 q-10 14 0 30" /><path class="w w2" d="M8 220 q-16 20 0 42" /><path class="w w3" d="M-4 214 q-22 26 0 54" />
        <path class="w w1" d="M220 226 q10 14 0 30" /><path class="w w2" d="M232 220 q16 20 0 42" /><path class="w w3" d="M244 214 q22 26 0 54" />
      </g>

      <!-- основание, щель, ткань, верхний обод -->
      <path d="M28 238 V254 A92 26 0 0 0 212 254 V238 Z" :fill="`url(#${id}rim)`" />
      <path d="M30 230 V238 A90 25 0 0 0 210 238 V230 Z" fill="#090A0F" />
      <path class="slit" d="M30 236 A90 25 0 0 0 210 236" fill="none" :stroke="`url(#${id}ring)`" stroke-width="2.5" />
      <path d="M28 66 V230 A92 26 0 0 0 212 230 V66 Z" :fill="`url(#${id}fab)`" />
      <path d="M28 66 V230 A92 26 0 0 0 212 230 V66 Z" :fill="`url(#${id}dots)`" />
      <path d="M26 50 V66 A94 27 0 0 0 214 66 V50 Z" :fill="`url(#${id}rim)`" />
      <ellipse cx="120" cy="50" rx="94" ry="27" :fill="`url(#${id}top)`" stroke="#4A4D5C" stroke-width="1" />

      <!-- кольцо подсветки -->
      <g class="ring">
        <ellipse cx="120" cy="50" rx="52" ry="15" fill="none" :stroke="`url(#${id}ring)`" stroke-width="7" :filter="`url(#${id}blur)`" class="halo" />
        <ellipse cx="120" cy="50" rx="52" ry="15" fill="none" :stroke="`url(#${id}ring)`" stroke-width="3.2" />
      </g>
      <!-- сенсорные кнопки и микрофоны -->
      <g stroke="#C9CCDA" stroke-width="1.6" stroke-linecap="round" fill="none" opacity=".85">
        <path d="M84 50 h10" /><path d="M146 50 h10 M151 46.5 v7" />
        <ellipse cx="120" cy="57.5" rx="5" ry="1.8" /><path d="M117 42 l6 2.4 M120 40.5 v4.5" />
      </g>
      <g fill="#0B0C12"><circle cx="71" cy="36" r="1.4" /><circle cx="169" cy="36" r="1.4" /><circle cx="71" cy="64" r="1.4" /><circle cx="169" cy="64" r="1.4" /></g>
    </svg>
  </div>
</template>

<style scoped>
.spk { --c1: #5B5FEF; --c2: #8487F7; --c3: #5B5FEF; --glow: .35; aspect-ratio: 240 / 296; }
.c1 { stop-color: var(--c1); transition: stop-color 500ms; }
.c2 { stop-color: var(--c2); transition: stop-color 500ms; }
.c3 { stop-color: var(--c3); transition: stop-color 500ms; }
.halo, .floor, .slit { opacity: var(--glow); transition: opacity 400ms; }
.ring { transform-origin: 120px 50px; }
.w { stroke: var(--c2); opacity: 0; }

.is-idle .ring { animation: breathe 4s ease-in-out infinite; }
.is-listening { --c1: #18C8F0; --c2: #3FA2FF; --c3: #18C8F0; --glow: .8; }
.is-listening .ring { animation: breathe 1.1s ease-in-out infinite; }
.is-thinking { --c1: #5B5FEF; --c2: #18C8F0; --c3: #C65BF2; --glow: .6; }
.is-thinking .ring { animation: think 1.4s ease-in-out infinite; }
.is-speaking { --c1: #18C8F0; --c2: #8A5BFF; --c3: #F255C8; --glow: 1; }
.is-speaking .ring { animation: speak 620ms ease-in-out infinite; }
.is-speaking .w { animation: emit 1.5s ease-out infinite; }
.is-speaking .w2 { animation-delay: .22s; }
.is-speaking .w3 { animation-delay: .44s; }

@keyframes breathe { 0%, 100% { opacity: .7 } 50% { opacity: 1 } }
@keyframes think { 0%, 100% { opacity: .55; transform: scale(.94) } 50% { opacity: 1; transform: scale(1) } }
@keyframes speak { 0%, 100% { transform: scale(1) } 50% { transform: scale(1.07) } }
@keyframes emit { 0% { opacity: 0 } 25% { opacity: .9 } 100% { opacity: 0 } }
@media (prefers-reduced-motion: reduce) { .ring, .w { animation: none !important } .is-speaking .w { opacity: .6 } }
</style>
