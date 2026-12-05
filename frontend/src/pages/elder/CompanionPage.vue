<script setup lang="ts">
// Собеседник близкого. Два режима (?m=ask|talk):
// - «Сұрақ қойыңыз»: спросить голосом или кнопкой-подсказкой — ответ только по фактам семьи;
// - «Әңгімелесейік»: тёплый разговор по альбому «Мен туралы», один вопрос за раз.
// Если человеку страшно или одиноко, сервер сам сообщит родным.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Home, MapPinned, Mic, MessageCircleQuestion, MessagesSquare, Square } from 'lucide-vue-next'
import { api, ApiError } from '../../api'
import type { CompanionMode, CompanionResult, CompanionTurn } from '../../api/types'
import { useAudioUnlock } from '../../composables/useAudioUnlock'
import { useRecorder } from '../../composables/useRecorder'
import { useElder } from '../../composables/elder/useElder'
import { useElderShell } from '../../composables/elder/useElderShell'
import ElderLayout from '../../components/elder/ElderLayout.vue'
import ElderButton from '../../components/elder/ElderButton.vue'
import Speaker, { type SpeakerState } from '../../components/speaker/Speaker.vue'

const route = useRoute()
const router = useRouter()
const elder = useElder()
const { t, speechLang } = elder
const audio = useAudioUnlock()
const rec = useRecorder({ maxMs: 10_000, silenceMs: 1600 })

useElderShell()
elder.setToken(String(route.params.token))

const mode = computed<CompanionMode>(() => (route.query.m === 'talk' ? 'talk' : 'ask'))
const busy = ref(false)
const failed = ref('')
const last = ref<CompanionResult | null>(null)
const heard = ref('')
const history = ref<CompanionTurn[]>([])
const memoryId = ref<number | null>(null)

const chips = computed(() => mode.value === 'ask'
  ? [t('companion.q_day'), t('companion.q_med'), t('companion.q_next'), t('companion.q_who')]
  : [t('companion.t_more'), t('companion.t_other')])

async function ask(input: { audio?: Blob; text?: string }) {
  if (busy.value) return
  busy.value = true
  failed.value = ''
  audio.stop()
  try {
    const r = await api.elderCompanion(elder.token.value, mode.value, {
      ...input, history: history.value, memoryId: memoryId.value,
    })
    heard.value = r.heard ?? input.text ?? ''
    last.value = r
    if (heard.value) history.value.push({ who: 'elder', text: heard.value })
    history.value.push({ who: 'agent', text: r.answer })
    history.value = history.value.slice(-6)
    if (r.memory) memoryId.value = r.memory.id
    void audio.play({ url: r.audio_url, text: r.answer, lang: speechLang.value, chime: false })
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) elder.badToken.value = true
    failed.value = t('elder.no_internet')
  } finally {
    busy.value = false
  }
}

async function listen() {
  if (rec.recording.value) { rec.stop(); return }
  audio.stop()
  const blob = await rec.record()
  if (rec.denied.value) { failed.value = t('elder.no_mic'); return }
  if (blob && blob.size > 800) await ask({ audio: blob })
}

function chip(text: string) {
  // «другое воспоминание» — начинаем разговор заново с новой фотографии
  if (mode.value === 'talk' && text === t('companion.t_other')) {
    history.value = []
    memoryId.value = null
    void ask({})
    return
  }
  void ask({ text })
}

function start() {
  history.value = []
  memoryId.value = null
  last.value = null
  heard.value = ''
  failed.value = ''
  // в разговоре агент начинает сам: тёплая деталь из альбома и вопрос
  if (mode.value === 'talk') void ask({})
}
onMounted(start)
watch(mode, start)
onBeforeUnmount(() => { rec.cancel(); audio.stop() })

const switchMode = () => router.replace({ query: { m: mode.value === 'ask' ? 'talk' : 'ask' } })
const home = () => router.replace(`/e/${elder.token.value}`)
const lost = () => { audio.stop(); void router.push(`/e/${elder.token.value}/lost`) }
// колонка-собеседник: кольцо показывает, слушает она, думает или говорит
const speaker = computed<SpeakerState>(() => {
  if (rec.recording.value) return 'listening'
  if (busy.value) return 'thinking'
  return audio.speaking.value ? 'speaking' : 'idle'
})
const status = computed(() => {
  if (rec.recording.value) return t('elder.listening')
  if (busy.value) return t('elder.processing')
  return mode.value === 'ask' ? t('companion.ask_hint') : t('companion.talk_hint')
})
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
      <div class="flex items-center gap-4">
        <div class="min-w-0 flex-1">
          <h1 class="text-elder-title font-bold tracking-[-0.02em]">{{ mode === 'ask' ? t('companion.ask_title') : t('companion.talk_title') }}</h1>
          <p class="mt-2 text-elder-body text-white/90" role="status">{{ status }}</p>
        </div>
        <Speaker :state="speaker" dark class="w-24 shrink-0 animate-float" data-test="speaker" :data-state="speaker" />
      </div>
    </template>

    <img
      v-if="mode === 'talk' && last?.memory?.photo_url"
      :src="last.memory.photo_url" alt=""
      class="mb-4 aspect-[4/3] w-full rounded-card object-cover shadow-soft"
    >
    <p v-if="mode === 'talk' && last?.memory" class="-mt-2 mb-3 text-elder-body text-muted">
      {{ last.memory.title }}<template v-if="last.memory.year"> · {{ last.memory.year }}</template>
    </p>

    <p v-if="heard" :key="heard" class="mb-3 animate-slide-in rounded-card bg-surface-2 p-4 text-elder-body text-muted" data-test="heard">«{{ heard }}»</p>

    <section v-if="last" :key="last.answer" class="animate-fade-up rounded-card bg-surface p-5 shadow-soft" aria-live="polite" data-test="answer">
      <p class="text-elder-phrase font-semibold leading-snug">{{ last.answer }}</p>
    </section>
    <!-- «где я»: сразу большая кнопка записки для прохожего -->
    <button
      v-if="last?.lost" type="button" data-test="lost"
      class="press mt-4 flex w-full items-center gap-4 rounded-card bg-coral p-5 text-left text-coral-ink shadow-soft"
      @click="lost"
    >
      <MapPinned :size="44" :stroke-width="2.5" class="shrink-0" aria-hidden="true" />
      <span class="text-elder-title font-bold leading-tight tracking-[-0.02em]">{{ t('elder.lost') }}</span>
    </button>
    <div v-else-if="busy" class="h-28 animate-shimmer rounded-card bg-surface-2" aria-hidden="true" />

    <p v-if="failed" class="mt-3 rounded-card bg-coral p-4 text-elder-body text-coral-ink" role="alert">{{ failed }}</p>

    <div class="stagger mt-5 flex flex-wrap gap-2">
      <button
        v-for="c in chips" :key="c" type="button" :disabled="busy || rec.recording.value"
        class="press min-h-14 rounded-full border border-line bg-surface px-5 text-elder-body font-semibold shadow-soft disabled:opacity-50"
        @click="chip(c)"
      >
        {{ c }}
      </button>
    </div>

    <template #actions>
      <ElderButton big variant="ink" :icon="rec.recording.value ? Square : Mic" :disabled="busy" data-test="mic" @click="listen">
        {{ rec.recording.value ? t('companion.stop') : (mode === 'ask' ? t('companion.speak') : t('companion.answer')) }}
      </ElderButton>
      <div class="grid grid-cols-2 gap-3">
        <ElderButton stack :icon="mode === 'ask' ? MessagesSquare : MessageCircleQuestion" @click="switchMode">
          {{ mode === 'ask' ? t('elder.talk') : t('elder.ask') }}
        </ElderButton>
        <ElderButton stack :icon="Home" @click="home">{{ t('elder.home') }}</ElderButton>
      </div>
    </template>
  </ElderLayout>
</template>
