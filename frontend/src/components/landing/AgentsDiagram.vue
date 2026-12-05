<script setup lang="ts">
// «Где здесь ИИ»: четыре агента по ходу данных. Три на модели (индиго, ✦), дежурный по правилам (lime, щит).
import { useI18n } from 'vue-i18n'
import { ArrowDown, Cpu, Sparkles } from 'lucide-vue-next'
const { t } = useI18n()
const agents = [
  { n: 1, icon: 'speech', model: true },
  { n: 2, icon: 'bell', model: true },
  { n: 3, icon: 'shield', model: false },
  { n: 4, icon: 'calendar', model: true },
]
</script>

<template>
  <figure>
    <ol class="grid gap-2 md:grid-cols-2 md:gap-3">
      <li v-for="(a, i) in agents" :key="a.n" v-reveal="i * 120" class="flex flex-col">
        <div class="lift group relative flex h-full items-start gap-3 overflow-hidden rounded-tile p-4" :class="a.model ? 'bg-indigo-soft' : 'bg-primary text-on-primary'">
          <span class="flow pointer-events-none absolute inset-x-0 bottom-0 h-[3px]" :style="{ animationDelay: `${i * 900}ms` }" aria-hidden="true" />
          <img :src="`/icons/${a.icon}.webp`" alt="" width="48" height="48" class="size-12 shrink-0 transition-transform duration-500 group-hover:scale-110" loading="lazy" />
          <div class="min-w-0 flex-1">
            <div class="flex flex-wrap items-center gap-2">
              <h3 class="text-h3">{{ t(`landing.agent${a.n}_t`) }}</h3>
              <span class="inline-flex h-7 items-center gap-1 rounded-full px-2.5 text-caption font-semibold"
                :class="a.model ? 'bg-indigo text-white' : 'bg-lime text-ink'">
                <Sparkles v-if="a.model" class="size-3.5 animate-glow" aria-hidden="true" /><Cpu v-else class="size-3.5" aria-hidden="true" />
                {{ a.model ? t('landing.on_model') : t('landing.on_rules') }}
              </span>
            </div>
            <p class="mt-1 text-small" :class="a.model ? 'text-muted' : 'opacity-80'">{{ t(`landing.agent${a.n}_d`) }}</p>
          </div>
        </div>
        <ArrowDown v-if="i < agents.length - 1" class="mx-auto my-1 size-5 text-muted md:hidden" aria-hidden="true" />
      </li>
    </ol>
    <figcaption v-reveal="200" class="mt-4 flex items-start gap-2 rounded-tile border-[1.5px] border-line p-4 text-body font-semibold">
      <img src="/icons/shield.webp" alt="" width="28" height="28" class="size-7 shrink-0" loading="lazy" />
      {{ t('landing.ai_caption') }}
    </figcaption>
  </figure>
</template>

<style scoped>
/* данные идут от агента к агенту: бегущая полоска по очереди */
.flow { background: linear-gradient(90deg, transparent, #18C8F0, #8A5BFF, transparent); background-size: 50% 100%; background-repeat: no-repeat; animation: run 3.6s linear infinite; opacity: .9; }
@keyframes run { 0% { background-position: -100% 0 } 25%, 100% { background-position: 300% 0 } }
</style>
