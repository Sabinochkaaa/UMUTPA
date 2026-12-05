<script setup lang="ts">
// Полоса близких на компьютере (как «истории» в соцсетях): первой — «+ Добавить»,
// дальше карточки «Кто это?». Кольцо — индиго, если голос записан, иначе серое.
import { RouterLink } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { Plus, Mic } from 'lucide-vue-next'
import type { Card } from '../../api/types'

defineProps<{ cards: Card[] | null }>()
const { t, te } = useI18n()
const rel = (r: string) => (te(`relation.${r}`) ? t(`relation.${r}`) : r)
</script>

<template>
  <section class="rounded-card bg-surface px-5 py-4 shadow-soft" :aria-label="t('nav.people')">
    <ul class="stagger no-scrollbar -mx-1 flex gap-4 overflow-x-auto px-1 pt-1 pb-1">
      <li class="w-[84px] shrink-0">
        <RouterLink to="/app/people/new" class="press group flex flex-col items-center gap-2 text-center">
          <span class="grid size-[76px] place-items-center rounded-full border-2 border-dashed border-line bg-canvas text-primary transition-colors duration-200 group-hover:border-primary group-hover:bg-indigo-soft">
            <span class="grid size-10 place-items-center rounded-full bg-primary text-on-primary shadow-[0_6px_16px_-6px_rgb(91_95_239/0.6)] transition-transform duration-300 ease-soft group-hover:rotate-90">
              <Plus class="size-5" :stroke-width="2.5" aria-hidden="true" />
            </span>
          </span>
          <span class="w-full truncate text-caption font-semibold text-ink">{{ t('desk.people_add') }}</span>
        </RouterLink>
      </li>

      <template v-if="cards">
        <li v-for="c in cards" :key="c.id" class="w-[84px] shrink-0">
          <RouterLink :to="`/app/people/${c.id}`" class="press group flex flex-col items-center gap-2 text-center" :title="`${c.name} · ${rel(c.relation)}`">
            <span
              class="relative grid size-[76px] place-items-center rounded-full p-[3px] transition-transform duration-300 ease-soft group-hover:-translate-y-0.5"
              :class="c.voice_recorded ? 'bg-gradient-to-tr from-primary to-[#B9A6FF]' : 'bg-line'"
            >
              <span class="block size-full rounded-full bg-surface p-[3px]">
                <img v-if="c.photo_url" :src="c.photo_url" :alt="c.name" class="size-full rounded-full object-cover transition-transform duration-300 ease-soft group-hover:scale-105" loading="lazy" decoding="async" />
                <span v-else class="grid size-full place-items-center rounded-full bg-indigo-soft text-h2 font-bold text-primary" aria-hidden="true">{{ c.name.trim().charAt(0).toUpperCase() || '?' }}</span>
              </span>
              <span v-if="c.voice_recorded" class="absolute right-0 bottom-0 grid size-6 place-items-center rounded-full bg-primary text-on-primary ring-2 ring-surface" :title="t('people.voice_recorded')">
                <Mic class="size-3.5" :stroke-width="2.5" aria-hidden="true" />
              </span>
            </span>
            <span class="w-full min-w-0">
              <span class="block truncate text-caption font-semibold text-ink">{{ c.name }}</span>
              <span class="block truncate text-[0.75rem] leading-4 text-muted">{{ rel(c.relation) }}</span>
            </span>
          </RouterLink>
        </li>
      </template>
      <template v-else>
        <li v-for="i in 5" :key="i" class="flex w-[84px] shrink-0 flex-col items-center gap-2" aria-hidden="true">
          <span class="size-[76px] skeleton rounded-full" />
          <span class="h-3 w-14 skeleton rounded-full" />
        </li>
      </template>
    </ul>
  </section>
</template>
