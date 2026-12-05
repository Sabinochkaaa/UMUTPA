<script setup lang="ts">
// 4.10 Близкие: карточки «Кто это?» сеткой, плитка «+ Адам қосу».
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { BookHeart, Mic, Plus, Video, Volume2 } from 'lucide-vue-next'
import { useMyCircle } from '../../composables/useMyCircle'
import { api } from '../../api'
import type { Card } from '../../api/types'
import { useSession } from '../../stores/session'
import PageTitle from '../../components/ui/PageTitle.vue'
import Button from '../../components/ui/Button.vue'
import ErrorText from '../../components/ui/ErrorText.vue'
import PersonPhoto from '../../components/people/PersonPhoto.vue'

const { t, te } = useI18n()
const session = useSession()
const cards = ref<Card[] | null>(null)
const error = ref<string | null>(null)

async function load() {
  error.value = null
  try {
    cards.value = await api.cards()
  } catch {
    error.value = t('more.load_error')
  }
}
onMounted(load)
const myCircle = useMyCircle()
const isMe = (c: Card) => !!c.relative_id && c.relative_id === session.family?.me.id
const rel = (r: string) => (te(`relation.${r}`) ? t(`relation.${r}`) : te(`link.roles.${r}`) ? t(`link.roles.${r}`) : r)
</script>

<template>
  <div class="px-5 pt-8 lg:px-0 lg:pt-0">
    <PageTitle :title="t('nav.people')" :subtitle="t('people.subtitle', { name: session.family?.elder_name ?? '' })" />
    <div class="mb-4 flex flex-wrap gap-2">
      <Button variant="secondary" size="sm" :loading="myCircle.opening.value" @click="myCircle.open()">
        <Video class="size-5" /> {{ myCircle.hasMine(cards) ? t('circle.mine') : t('circle.mine_btn') }}
      </Button>
      <RouterLink to="/app/memories" class="press btn btn-soft inline-flex min-h-12 items-center gap-2 rounded-full bg-lime px-5 text-small font-semibold text-lime-ink">
        <BookHeart class="size-5" /> {{ t('about.link') }}
      </RouterLink>
    </div>

    <div v-if="error" class="rounded-card bg-surface shadow-soft p-5">
      <ErrorText :text="error" />
      <Button class="mt-4" variant="secondary" @click="load">{{ t('common.retry') }}</Button>
    </div>

    <div v-else-if="!cards" class="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4" aria-busy="true">
      <div v-for="i in 4" :key="i" class="skeleton aspect-[3/4] rounded-card" />
    </div>

    <div v-else-if="cards.length === 0" class="flex flex-col items-center rounded-card bg-surface shadow-soft px-6 py-10 text-center">
      <img src="/icons/heart.webp" alt="" width="96" height="96" class="sun-float size-24" />
      <p class="mt-4 max-w-sm text-body">{{ t('people.empty') }}</p>
      <RouterLink to="/app/people/new" class="press btn btn-primary mt-6 inline-flex min-h-14 items-center gap-2 rounded-full bg-primary px-6 font-semibold text-on-primary">
        <Plus class="size-5" /> {{ t('people.add') }}
      </RouterLink>
    </div>

    <ul v-else class="stagger grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4">
      <li v-for="c in cards" :key="c.id">
        <RouterLink :to="`/app/people/${c.id}`" class="press card-link flex h-full flex-col rounded-card bg-surface shadow-soft p-3 pb-4">
          <div class="relative">
            <video v-if="c.video_url && !c.photo_url" :src="c.video_url" muted loop autoplay playsinline preload="metadata"
              class="aspect-square w-full rounded-full bg-surface-2 object-cover" aria-hidden="true" />
            <PersonPhoto v-else :src="c.photo_url" :name="c.name" />
            <span v-if="c.video_url" class="absolute right-2 bottom-2 inline-flex items-center gap-1 rounded-full bg-lime px-2 py-0.5 text-caption font-semibold text-lime-ink shadow-soft">
              <Video class="size-3.5" :stroke-width="2.5" aria-hidden="true" /> {{ t('circle.has') }}
            </span>
          </div>
          <div class="mt-3 min-w-0 px-1">
            <h2 class="truncate text-h3">{{ c.name }}<span v-if="isMe(c)" class="ml-1.5 align-middle text-caption font-semibold text-primary">· {{ t('circle.you') }}</span></h2>
            <p class="truncate text-small text-muted">{{ rel(c.relation) }}</p>
            <span
              class="mt-3 inline-flex min-h-7 max-w-full items-center gap-1 rounded-full px-2.5 py-1 text-caption font-semibold"
              :class="c.voice_recorded ? 'bg-lime text-ink' : 'bg-surface-2 text-ink'"
            >
              <Mic v-if="c.voice_recorded" class="size-4 shrink-0" :stroke-width="2.5" aria-hidden="true" />
              <Volume2 v-else class="size-4 shrink-0" :stroke-width="2.5" aria-hidden="true" />
              <span class="leading-tight">{{ c.voice_recorded ? t('people.voice_recorded') : t('people.tts') }}</span>
            </span>
          </div>
        </RouterLink>
      </li>
      <li>
        <RouterLink to="/app/people/new" class="press group flex h-full min-h-48 flex-col items-center justify-center gap-3 rounded-card border-2 border-dashed border-line p-4 text-center transition-colors duration-200 ease-soft hover:border-primary hover:bg-indigo-soft/60">
          <span class="grid size-14 place-items-center rounded-full bg-primary text-on-primary shadow-[0_6px_16px_-6px_rgb(91_95_239/0.6)] transition-transform duration-300 ease-soft group-hover:rotate-90"><Plus class="size-7" :stroke-width="2.5" /></span>
          <span class="text-body font-semibold">{{ t('people.add') }}</span>
        </RouterLink>
      </li>
    </ul>
  </div>
</template>
