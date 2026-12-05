<script setup lang="ts">
// «Мен туралы / Обо мне»: альбомы, которые собрали родные. Сначала альбомы крупными плитками,
// внутри — по одной записи: фото, год, рассказ, «Тыңдау». Напоминание возвращает на главный экран.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useSwipe } from '@vueuse/core'
import { ChevronLeft, ChevronRight, Home, LayoutGrid, Play } from 'lucide-vue-next'
import { api, ApiError } from '../../api'
import type { Memory } from '../../api/types'
import { useAudioUnlock } from '../../composables/useAudioUnlock'
import { usePolling } from '../../composables/usePolling'
import { useElder } from '../../composables/elder/useElder'
import { useElderShell } from '../../composables/elder/useElderShell'
import ElderLayout from '../../components/elder/ElderLayout.vue'
import ElderButton from '../../components/elder/ElderButton.vue'

const route = useRoute()
const router = useRouter()
const elder = useElder()
const { t, speechLang, activeEvent } = elder
const audio = useAudioUnlock()

useElderShell()
elder.setToken(String(route.params.token))
usePolling(elder.refresh, 10_000)

const home = () => router.replace(`/e/${elder.token.value}`)
watch(activeEvent, (ev) => { if (ev) void home() }, { immediate: true })

const items = ref<Memory[] | null>(null)
const failed = ref(false)
async function load() {
  try {
    items.value = await api.elderMemories(elder.token.value)
    failed.value = false
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) elder.badToken.value = true
    failed.value = true
  }
}
void load()

const other = computed(() => t('about.other'))
const albums = computed(() => {
  const map = new Map<string, Memory[]>()
  for (const x of items.value ?? []) {
    const k = x.album || other.value
    map.set(k, [...(map.get(k) ?? []), x])
  }
  return [...map.entries()].map(([name, list]) => ({ name, list, cover: list.find((x) => x.photo_url)?.photo_url ?? null }))
})

// один альбом — сразу внутрь, без лишнего шага
const album = ref<string | null>(null)
const opened = computed(() => album.value ?? (albums.value.length === 1 ? albums.value[0].name : null))
const list = computed(() => albums.value.find((a) => a.name === opened.value)?.list ?? [])
const i = ref(0)
const item = computed(() => list.value[i.value] ?? null)
const n = computed(() => list.value.length)

function openAlbum(name: string) { audio.stop(); album.value = name; i.value = 0 }
function toAlbums() { audio.stop(); album.value = null; i.value = 0 }
function go(d: number) {
  if (!n.value) return
  audio.stop()
  i.value = (i.value + d + n.value) % n.value
}
function listen() {
  const x = item.value
  if (!x) return
  const text = [x.title, x.year ? String(x.year) : '', x.text].filter(Boolean).join('. ')
  void audio.play({ url: x.audio_url, text, lang: speechLang.value, chime: false })
}

const photoEl = ref<HTMLElement | null>(null)
const { direction } = useSwipe(photoEl, {
  threshold: 60,
  onSwipeEnd: () => {
    if (direction.value === 'left') go(1)
    else if (direction.value === 'right') go(-1)
  },
})
onBeforeUnmount(() => audio.stop())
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
        <h1 class="min-w-0 truncate text-elder-title font-bold tracking-[-0.02em]">{{ opened ?? t('elder.about') }}</h1>
        <p v-if="opened && n" class="tabular text-white/85">{{ t('elder.counter', { i: i + 1, n }) }}</p>
      </div>
    </template>

    <div v-if="!items" class="flex flex-1 items-center justify-center">
      <p class="text-elder-title" role="status">{{ failed ? t('elder.no_internet') : t('elder.processing') }}</p>
    </div>

    <div v-else-if="!items.length" class="mx-rise rounded-card bg-surface p-6 text-center shadow-soft">
      <p class="text-[5rem] leading-none" aria-hidden="true">📷</p>
      <p class="mt-4 text-elder-phrase">{{ t('elder.about_empty') }}</p>
    </div>

    <!-- альбомы -->
    <ul v-else-if="!opened" class="stagger grid grid-cols-2 gap-4">
      <li v-for="a in albums" :key="a.name">
        <button type="button" class="press flex w-full flex-col overflow-hidden rounded-card bg-surface text-left shadow-soft" @click="openAlbum(a.name)">
          <img v-if="a.cover" :src="a.cover" alt="" class="aspect-square w-full object-cover" draggable="false" />
          <span v-else class="grid aspect-square w-full place-items-center bg-indigo-soft text-[4rem]" aria-hidden="true">📖</span>
          <span class="block px-4 pt-3 text-elder-body font-bold leading-tight">{{ a.name }}</span>
          <span class="block px-4 pb-3 text-elder-body text-muted tabular">{{ a.list.length }}</span>
        </button>
      </li>
    </ul>

    <!-- одна запись -->
    <div v-else-if="item" :key="item.id" class="flex flex-col rounded-card bg-surface p-5 shadow-soft animate-pop">
      <div v-if="item.photo_url" ref="photoEl" class="touch-pan-y">
        <img :src="item.photo_url" :alt="item.title" class="max-h-[min(340px,calc(100dvh-34rem))] min-h-40 w-full rounded-[28px] object-cover" draggable="false" />
      </div>
      <div class="mt-4 flex items-baseline gap-3">
        <h2 v-if="item.title" class="min-w-0 text-elder-title tracking-[-0.02em]">{{ item.title }}</h2>
        <span v-if="item.year" class="shrink-0 rounded-full bg-lime px-3 py-0.5 text-elder-body font-bold text-lime-ink tabular">{{ item.year }}</span>
      </div>
      <p v-if="item.text" class="mt-3 text-elder-phrase">{{ item.text }}</p>
      <p v-if="item.author" class="mt-3 text-elder-body text-muted">{{ item.author }}</p>
    </div>

    <template #actions>
      <ElderButton v-if="item && opened" variant="ink" :icon="Play" @click="listen">{{ t('common.listen') }}</ElderButton>
      <div v-if="opened && n > 1" class="grid grid-cols-2 gap-4">
        <ElderButton :icon="ChevronLeft" stack @click="go(-1)">{{ t('elder.prev') }}</ElderButton>
        <ElderButton :icon="ChevronRight" stack @click="go(1)">{{ t('elder.next_card') }}</ElderButton>
      </div>
      <div class="grid gap-4" :class="opened && albums.length > 1 ? 'grid-cols-2' : 'grid-cols-1'">
        <ElderButton v-if="opened && albums.length > 1" :icon="LayoutGrid" stack @click="toAlbums">{{ t('elder.albums') }}</ElderButton>
        <ElderButton :icon="Home" :stack="!!opened && albums.length > 1" @click="home">{{ t('elder.home') }}</ElderButton>
      </div>
    </template>
  </ElderLayout>
</template>
