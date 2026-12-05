<script setup lang="ts">
// 3.2 Ожидание: часы, день недели и часть дня словами, что дальше, что уже сделано.
import { computed, ref } from 'vue'
import { useClock } from '../../composables/elder/useClock'
import { BookHeart, Check, ChevronRight, Clock, MapPin, MapPinned, MessageCircleQuestion, MessagesSquare, Phone, Pill, Users } from 'lucide-vue-next'
import type { Card } from '../../api/types'
import { useElder } from '../../composables/elder/useElder'
import { localParts } from '../../lib/time'
import { inAppBrowser, type GeoState } from '../../composables/elder/useElderGeo'
import ElderLayout from './ElderLayout.vue'
import ElderButton from './ElderButton.vue'

const props = defineProps<{ face?: Card | null; geo?: GeoState }>()
const emit = defineEmits<{ geo: []; check: []; who: [id?: number]; about: []; sos: []; lost: []; companion: [mode: 'ask' | 'talk'] }>()
const { poll, tz, t, dateLine, hm, relationWord } = useElder()
const now = useClock(5_000)
// семья включила карту, а точки не уходят: большая кнопка «разрешить» и подсказка, что делать
const geoOff = computed(() => !!props.geo && props.geo !== 'off' && props.geo !== 'ok')
const inApp = inAppBrowser()
const help = ref(false)
function allowGeo() {
  if (props.geo === 'denied') help.value = !help.value
  emit('geo') // снова спросить: если запрет снят в настройках — сразу заработает
}
const clock = computed(() => localParts(now.value, tz.value).time)

// Не больше трёх последних строк: кнопки остаются на своих местах внизу
const rows = computed(() => {
  const p = poll.value
  if (!p) return []
  const done = p.done_today.map((d) => ({ kind: 'done' as const, text: t('elder.done_row', { task: d.title, time: hm(d.time) }).replace(/^✓\s*/, '') }))
  const snoozed = p.snoozed.map((s) => ({ kind: 'snoozed' as const, text: t('elder.snoozed_row', { task: s.title, time: hm(s.until) }) }))
  return [...snoozed, ...done.slice(-3)].slice(0, 3)
})
</script>

<template>
  <ElderLayout>
    <template #hero>
      <div class="flex items-start justify-between gap-4">
        <p class="shrink-0 text-elder-clock tabular tracking-[-0.03em]">{{ clock.split(':')[0] }}<span class="clock-colon">:</span>{{ clock.split(':').slice(1).join(':') }}</p>
        <button
          type="button"
          class="press flex min-h-18 min-w-0 max-w-36 flex-1 items-center justify-center rounded-[1.5rem] bg-surface px-3 text-center text-[1.375rem] leading-6 font-bold text-coral-ink shadow-float"
          @click="$emit('sos')"
        >
          {{ t('elder.sos') }}
        </button>
      </div>
      <p class="mt-1 text-elder-body text-white/90">{{ dateLine(now, true) }}</p>
    </template>

    <!-- вышел за домашнюю зону: первым делом — помощь -->
    <button v-if="poll?.outside" type="button" class="press mx-rise mb-4 flex w-full items-center gap-4 rounded-card bg-coral p-5 text-left text-coral-ink shadow-soft" @click="$emit('lost')">
      <MapPinned class="size-12 shrink-0" aria-hidden="true" />
      <span class="min-w-0">
        <span class="block text-elder-body">{{ t('elder.lost_far') }}</span>
        <span class="block text-elder-title font-bold leading-tight tracking-[-0.02em]">{{ t('elder.lost') }}</span>
      </span>
    </button>

    <!-- геопозиция не уходит родным -->
    <section v-if="geoOff" class="mx-rise mb-4 rounded-card bg-surface p-5 shadow-soft" data-test="geo">
      <p class="flex items-center gap-3 text-elder-body font-semibold">
        <MapPin :size="32" :stroke-width="2.5" class="shrink-0 text-coral-ink" aria-hidden="true" />
        {{ geo === 'asking' ? t('elder.geo_asking') : t('elder.geo_off') }}
      </p>
      <p v-if="inApp" class="mt-2 text-elder-body text-muted" data-test="geo-inapp">{{ t('elder.geo_inapp') }}</p>
      <button
        v-if="geo !== 'asking'" type="button" data-test="geo-allow"
        class="press mt-3 min-h-16 w-full rounded-card bg-ink px-5 text-elder-body font-bold text-white"
        @click="allowGeo"
      >
        {{ t('elder.geo_allow') }}
      </button>
      <ol v-if="geo === 'denied' && help" class="mt-3 list-decimal space-y-2 pl-6 text-elder-body text-muted" data-test="geo-help">
        <li>{{ t('elder.geo_help_ios') }}</li>
        <li>{{ t('elder.geo_help_android') }}</li>
        <li>{{ t('elder.geo_help_reload') }}</li>
      </ol>
    </section>

    <!-- дело через 10 / 5 минут -->
    <section v-if="poll?.soon" class="mx-rise mb-4 flex items-center gap-4 rounded-card bg-amber p-5 text-amber-ink shadow-soft" role="status" data-test="soon">
      <Clock :size="40" :stroke-width="2.5" class="shrink-0 animate-glow" aria-hidden="true" />
      <span class="min-w-0">
        <span class="block text-elder-body font-semibold">{{ t('elder.soon', { n: poll.soon.lead }) }}</span>
        <span class="block text-elder-title font-bold leading-tight tracking-[-0.02em]">{{ poll.soon.title }}</span>
      </span>
    </section>

    <section class="mx-rise rounded-card bg-surface p-5 shadow-soft [--d:60ms]">
      <template v-if="poll?.next">
        <h2 class="text-elder-title tracking-[-0.02em]">{{ t('elder.rest') }}</h2>
        <p class="mt-2 text-elder-body">{{ t('elder.next', { time: poll.next.time, task: poll.next.title }) }}</p>
      </template>
      <h2 v-else class="text-elder-phrase font-bold">{{ t('elder.all_done') }}</h2>
    </section>

    <!-- «Таныйсыз ба?»: лицо родственника дня — кружок без звука, тап открывает «Кто это?» -->
    <button v-if="face" type="button" class="press mx-rise mt-4 flex w-full items-center gap-4 rounded-card bg-surface p-3 pr-4 text-left shadow-soft [--d:130ms]" @click="$emit('who', face.id)">
      <video v-if="face.video_url" :src="face.video_url" :poster="face.photo_url ?? undefined" muted loop autoplay playsinline preload="auto"
        class="size-20 shrink-0 rounded-full bg-surface-2 object-cover ring-4 ring-lime" aria-hidden="true" />
      <img v-else-if="face.photo_url" :src="face.photo_url" alt="" class="size-20 shrink-0 rounded-full object-cover ring-4 ring-lime" />
      <span class="min-w-0 flex-1">
        <span class="block text-elder-body text-muted">{{ t('elder.face_of_day') }}</span>
        <span class="block truncate text-elder-title font-bold tracking-[-0.02em]">{{ face.name }}</span>
        <span v-if="relationWord(face.relation)" class="block truncate text-elder-body text-muted">{{ relationWord(face.relation) }}</span>
      </span>
      <ChevronRight class="size-8 shrink-0 text-muted" aria-hidden="true" />
    </button>

    <section v-if="rows.length" class="mx-rise mt-5 [--d:200ms]" :class="face ? '[@media(max-height:900px)]:hidden' : ''">
      <h3 class="text-elder-body text-muted">{{ t('elder.done_today') }}</h3>
      <ul class="mt-1 flex flex-col gap-1">
        <li v-for="(r, i) in rows" :key="i" class="flex items-start gap-3 text-elder-body" :class="rows.length > 2 && i === 0 ? '[@media(max-height:820px)]:hidden' : ''">
          <span
            class="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full text-ink"
            :class="r.kind === 'done' ? 'bg-lime' : 'bg-amber'"
            aria-hidden="true"
          >
            <component :is="r.kind === 'done' ? Check : Clock" :size="18" :stroke-width="3" />
          </span>
          <span class="min-w-0">{{ r.text }}</span>
        </li>
      </ul>
    </section>

    <template #actions>
      <ElderButton v-if="poll?.has_meds" :icon="Pill" @click="$emit('check')">{{ t('elder.check_med') }}</ElderButton>
      <div class="grid grid-cols-2 gap-4">
        <ElderButton :icon="Users" stack @click="$emit('who')">{{ t('elder.who') }}</ElderButton>
        <ElderButton :icon="BookHeart" stack @click="$emit('about')">{{ t('elder.about') }}</ElderButton>
      </div>
      <div class="grid grid-cols-2 gap-4">
        <ElderButton :icon="MessageCircleQuestion" stack @click="$emit('companion', 'ask')">{{ t('elder.ask') }}</ElderButton>
        <ElderButton :icon="MessagesSquare" stack @click="$emit('companion', 'talk')">{{ t('elder.talk') }}</ElderButton>
      </div>
      <div v-if="poll?.call || poll?.geo" class="grid gap-4" :class="poll?.call && poll?.geo && !poll?.outside ? 'grid-cols-2' : 'grid-cols-1'">
        <ElderButton v-if="poll?.call" :icon="Phone" :stack="!!poll?.geo && !poll?.outside" :href="`tel:${poll.call.phone}`">{{ t('elder.call', { name: poll.call.name }) }}</ElderButton>
        <ElderButton v-if="poll?.geo && !poll?.outside" :icon="MapPinned" :stack="!!poll?.call" @click="$emit('lost')">{{ t('elder.lost') }}</ElderButton>
      </div>
    </template>
  </ElderLayout>
</template>
