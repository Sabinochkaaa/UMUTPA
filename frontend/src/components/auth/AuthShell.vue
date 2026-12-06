<script setup lang="ts">
// Обёртка страниц входа: на телефоне — как раньше, одна колонка; на компьютере слева панель
// о продукте (зачем входить), справа форма.
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { BellRing, HandHeart, HeartPulse, Languages, ShieldCheck, Stethoscope, Users } from 'lucide-vue-next'

const props = withDefaults(defineProps<{ variant?: 'family' | 'pro' }>(), { variant: 'family' })
const { t } = useI18n()
const points = computed(() =>
  props.variant === 'pro'
    ? [
        { icon: Stethoscope, key: 'auth.side.pro_1' },
        { icon: BellRing, key: 'auth.side.pro_2' },
        { icon: HandHeart, key: 'auth.side.pro_3' },
      ]
    : [
        { icon: Languages, key: 'auth.side.family_1' },
        { icon: Users, key: 'auth.side.family_2' },
        { icon: HeartPulse, key: 'auth.side.family_3' },
      ],
)
</script>

<template>
  <div class="app-h relative flex overflow-x-hidden bg-canvas">
    <!-- кабинет специалистов: бумага, крупная антиква, записка на кнопке -->
    <aside v-if="variant === 'pro'" class="relative hidden w-[46%] max-w-[640px] shrink-0 flex-col justify-between border-r border-line px-14 py-12 lg:flex">
      <RouterLink to="/" class="font-serif text-[1.75rem] leading-none font-semibold tracking-[-0.02em]">Umutpa</RouterLink>
      <div>
        <h2 class="mx-rise max-w-md text-[2.75rem] leading-[1.1]">{{ t('auth.side.pro_title') }}</h2>
        <ol class="mt-12 space-y-6">
          <li v-for="(p, i) in points" :key="p.key" class="mx-rise flex items-baseline gap-5" :style="{ '--d': `${120 + i * 80}ms` }">
            <span class="paper-num shrink-0">0{{ i + 1 }}</span>
            <span class="text-[1.25rem] leading-snug">{{ t(p.key) }}</span>
          </li>
        </ol>
        <div class="paper-note mx-rise mt-14 ml-6 w-[260px] rounded-sm px-6 pt-6 pb-5 [--d:420ms]">
          <p class="font-mono text-[2rem] leading-none font-medium">9:00</p>
          <p class="mt-3 text-[1.125rem] leading-snug">{{ t('auth.side.note_text') }}</p>
        </div>
      </div>
      <p class="text-small text-muted">{{ t('auth.side.trust') }}</p>
    </aside>
    <aside v-else class="relative hidden w-[46%] max-w-[640px] shrink-0 flex-col justify-between overflow-hidden bg-primary p-12 text-on-primary lg:flex">
      <div class="pointer-events-none absolute -top-32 -right-24 size-[420px] animate-float rounded-full bg-white/10 blur-2xl [animation-duration:11s]" aria-hidden="true" />
      <div class="pointer-events-none absolute -bottom-40 -left-24 size-[460px] animate-float rounded-full bg-lime/25 blur-3xl [animation-delay:-4s] [animation-duration:14s]" aria-hidden="true" />
      <RouterLink to="/" class="relative flex items-center gap-3 text-h3 font-bold">
        <img src="/app-icon-192.png" alt="" width="44" height="44" class="size-11 rounded-thumb ring-2 ring-white/30" /> Umutpa
      </RouterLink>
      <div class="relative">
        <h2 class="mx-rise max-w-md text-[2.5rem] leading-[1.08] font-bold tracking-[-0.03em]">{{ t(`auth.side.${variant}_title`) }}</h2>
        <ul class="stagger mt-10 space-y-5">
          <li v-for="p in points" :key="p.key" class="flex items-start gap-4">
            <span class="grid size-11 shrink-0 place-items-center rounded-2xl bg-white/15 ring-1 ring-white/20"><component :is="p.icon" class="size-5" aria-hidden="true" /></span>
            <span class="pt-2.5 text-body leading-snug text-white/90">{{ t(p.key) }}</span>
          </li>
        </ul>
      </div>
      <p class="mx-fade relative flex items-center gap-2 text-small text-white/75 [animation-delay:500ms]"><ShieldCheck class="size-4.5 shrink-0" aria-hidden="true" /> {{ t('auth.side.trust') }}</p>
    </aside>
    <div class="relative flex min-w-0 flex-1 flex-col">
      <div class="blob-bg pointer-events-none absolute inset-x-0 top-0 h-[55%] opacity-90" aria-hidden="true" />
      <div class="relative flex flex-1 flex-col lg:justify-center lg:py-10">
        <slot />
      </div>
    </div>
  </div>
</template>
