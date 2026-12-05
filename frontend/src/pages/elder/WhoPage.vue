<script setup lang="ts">
// 3.8 Кто это? Фото со свечением, имя, кем приходится, фраза голосом родственника.
// Листать кнопками; свайп только дополнительно. Напоминание возвращает на главный экран.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useSwipe } from '@vueuse/core'
import { ChevronLeft, ChevronRight, Home, Play } from 'lucide-vue-next'
import { api, ApiError } from '../../api'
import type { Card } from '../../api/types'
import { useAudioUnlock } from '../../composables/useAudioUnlock'
import { usePolling } from '../../composables/usePolling'
import { useElder } from '../../composables/elder/useElder'
import { useElderShell } from '../../composables/elder/useElderShell'
import ElderLayout from '../../components/elder/ElderLayout.vue'
import ElderButton from '../../components/elder/ElderButton.vue'

const route = useRoute()
const router = useRouter()
const elder = useElder()
const { t, speechLang, activeEvent, relationWord } = elder
const audio = useAudioUnlock()

useElderShell()
elder.setToken(String(route.params.token))
usePolling(elder.refresh, 10_000)

const home = () => router.replace(`/e/${elder.token.value}`)

// Пришло напоминание — оно заменяет любой экран
watch(activeEvent, (ev) => { if (ev) void home() }, { immediate: true })

const cards = ref<Card[] | null>(null)
const failed = ref(false)
const i = ref(0)
async function load() {
  try {
    const list = await api.elderCards(elder.token.value)
    // с главного экрана («Таныйсыз ба?») открываемся сразу на нужном человеке
    const want = Number(route.query.c)
    const at = list.findIndex((c) => c.id === want)
    if (cards.value === null && at >= 0) i.value = at
    cards.value = list
    failed.value = false
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) elder.badToken.value = true
    failed.value = true
  }
}
void load()

const card = computed(() => cards.value?.[i.value] ?? null)
const n = computed(() => cards.value?.length ?? 0)

function go(d: number) {
  if (!n.value) return
  audio.stop()
  i.value = (i.value + d + n.value) % n.value
}
const videoEl = ref<HTMLVideoElement | null>(null)
const playing = ref(false)
function listen() {
  const c = card.value
  if (!c) return
  if (c.video_url && videoEl.value) {
    audio.stop()
    const v = videoEl.value
    v.loop = false
    v.currentTime = 0
    v.muted = false
    playing.value = true
    v.play().catch(() => { playing.value = false })
    return
  }
  void audio.play({ url: c.audio_url, text: c.phrase, lang: speechLang.value, chime: false })
}
// Кружок «живой» без звука по кругу: лицо двигается, его легче узнать; звук — по «Послушать»
function preview() {
  const v = videoEl.value
  if (!v) return
  playing.value = false
  v.muted = true
  v.loop = true
  v.play().catch(() => {})
}
function ended() { preview() }
watch(card, () => { playing.value = false; requestAnimationFrame(preview) })
watch(videoEl, (v) => { if (v) preview() })

const photoEl = ref<HTMLElement | null>(null)
const { direction } = useSwipe(photoEl, {
  threshold: 60,
  onSwipeEnd: () => {
    if (direction.value === 'left') go(1)
    else if (direction.value === 'right') go(-1)
  },
})

onBeforeUnmount(() => { audio.stop(); videoEl.value?.pause() })
</script>

<template>
  <div v-if="elder.badToken.value" class="flex min-h-dvh items-center bg-elder">
    <div class="mx-auto w-full max-w-[480px] px-6 py-12 text-ink">
      <p lang="kk" class="text-elder-phrase font-semibold">Сілтеме жұмыс істемейді. Туыстарыңыздан жаңасын сұраңыз.</p>
      <p lang="ru" class="mt-6 text-elder-body text-muted">Ссылка не работает. Попросите родственника прислать новую.</p>
    </div>
  </div>

  <ElderLayout v-else>
    <template #hero>
      <div class="flex items-baseline justify-between gap-4 text-elder-body">
        <h1 class="text-elder-title font-bold tracking-[-0.02em]">{{ t('elder.who') }}</h1>
        <p v-if="n" class="tabular text-white/85">{{ t('elder.counter', { i: i + 1, n }) }}</p>
      </div>
    </template>

    <div v-if="!cards" class="flex flex-1 items-center justify-center">
      <p class="text-elder-title" role="status">{{ failed ? t('elder.no_internet') : t('elder.processing') }}</p>
    </div>

    <div v-else-if="card" :key="card.id" class="flex flex-col items-center rounded-card bg-surface p-5 text-center shadow-soft animate-pop">
      <div ref="photoEl" class="relative aspect-square w-full max-w-[min(260px,calc(100dvh-38rem))] min-w-40 touch-pan-y">
        <!-- видео-кружок родственника: круг как в Telegram, звук по кнопке «Послушать» -->
        <video v-if="card.video_url" ref="videoEl" :src="card.video_url" :poster="card.photo_url ?? undefined" playsinline muted loop autoplay preload="auto"
          class="relative size-full rounded-full bg-surface-2 object-cover ring-4 ring-lime transition-shadow" :class="playing ? 'ring-8' : ''" :aria-label="card.name" @ended="ended" />
        <template v-else-if="card.photo_url">
          <img :src="card.photo_url" alt="" class="absolute inset-0 size-full scale-105 rounded-[40px] object-cover opacity-40 blur-2xl" aria-hidden="true" draggable="false" />
          <img :src="card.photo_url" :alt="card.name" class="relative size-full rounded-[40px] object-cover" draggable="false" />
        </template>
        <div v-else class="relative flex size-full items-center justify-center rounded-[40px] bg-surface-2 text-[6rem] font-bold text-muted" aria-hidden="true">
          {{ card.name.charAt(0) }}
        </div>
      </div>
      <h2 class="mt-4 text-elder-title tracking-[-0.02em]">{{ card.name }}</h2>
      <p v-if="relationWord(card.relation)" class="mt-1 text-elder-body text-muted">{{ relationWord(card.relation) }}</p>
      <p class="mt-3 text-elder-phrase">{{ card.phrase }}</p>
    </div>

    <template #actions>
      <ElderButton v-if="card" variant="ink" :icon="Play" @click="listen">{{ t('common.listen') }}</ElderButton>
      <div v-if="n > 1" class="grid grid-cols-2 gap-4">
        <ElderButton :icon="ChevronLeft" stack @click="go(-1)">{{ t('elder.prev') }}</ElderButton>
        <ElderButton :icon="ChevronRight" stack @click="go(1)">{{ t('elder.next_card') }}</ElderButton>
      </div>
      <ElderButton :icon="Home" @click="home">{{ t('elder.home') }}</ElderButton>
    </template>
  </ElderLayout>
</template>
