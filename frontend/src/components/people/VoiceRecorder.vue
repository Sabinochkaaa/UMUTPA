<script setup lang="ts">
// Голос для карточки: Жазу · Тоқтату · Қайта жазу · Тыңдау. До 15 секунд, без остановки по тишине.
import { computed, onBeforeUnmount, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { Mic, Pause, Play, RotateCcw, Square } from 'lucide-vue-next'
import { useRecorder } from '../../composables/useRecorder'
import { haptic } from '../../composables/useTelegram'
import Button from '../ui/Button.vue'

const props = defineProps<{ existingUrl: string | null }>()
const blob = defineModel<Blob | null>({ required: true })
const { t } = useI18n()

const MAX = 15
const rec = useRecorder({ maxMs: MAX * 1000 })
const seconds = ref(0)
let tick = 0
const localUrl = ref<string | null>(null)
const url = computed(() => localUrl.value ?? props.existingUrl)
const playing = ref(false)
let audio: HTMLAudioElement | null = null

async function start() {
  stopPlay()
  seconds.value = 0
  haptic.select()
  tick = window.setInterval(() => (seconds.value = Math.min(MAX, seconds.value + 1)), 1000)
  const b = await rec.record()
  clearInterval(tick)
  if (!b || b.size === 0) return
  blob.value = b
  if (localUrl.value) URL.revokeObjectURL(localUrl.value)
  localUrl.value = URL.createObjectURL(b)
  haptic.success()
}
function stop() { rec.stop() }

function togglePlay() {
  if (playing.value) return stopPlay()
  if (!url.value) return
  audio = new Audio(url.value)
  audio.onended = () => (playing.value = false)
  audio.onerror = () => (playing.value = false)
  playing.value = true
  audio.play().catch(() => (playing.value = false))
}
function stopPlay() {
  audio?.pause()
  audio = null
  playing.value = false
}
onBeforeUnmount(() => {
  clearInterval(tick)
  rec.cancel()
  stopPlay()
  if (localUrl.value) URL.revokeObjectURL(localUrl.value)
})
</script>

<template>
  <div>
    <div v-if="rec.recording.value" class="flex items-center gap-4" role="status" aria-live="polite">
      <span class="relative grid size-14 shrink-0 place-items-center rounded-full bg-coral-strong text-white">
        <span class="absolute inset-0 animate-ping rounded-full bg-coral-strong/30" aria-hidden="true" />
        <Mic class="relative size-6" :stroke-width="2.5" aria-hidden="true" />
      </span>
      <div class="min-w-0 flex-1">
        <p class="tabular text-body font-semibold">{{ t('more.recording', { s: seconds }) }}</p>
        <div class="mt-2 h-2 overflow-hidden rounded-full bg-surface-2" aria-hidden="true">
          <div class="h-full rounded-full bg-primary transition-[width] duration-1000 ease-linear" :style="{ width: `${(seconds / MAX) * 100}%` }" />
        </div>
      </div>
    </div>

    <div class="mt-4 flex flex-wrap gap-2" :class="{ 'mt-0': !rec.recording.value }">
      <Button v-if="rec.recording.value" variant="primary" @click="stop"><Square class="size-5" fill="currentColor" /> {{ t('action.stop') }}</Button>
      <template v-else-if="url">
        <Button variant="secondary" :aria-pressed="playing" @click="togglePlay">
          <Pause v-if="playing" class="size-5" /><Play v-else class="size-5" /> {{ t('common.listen') }}
        </Button>
        <Button variant="secondary" @click="start"><RotateCcw class="size-5" /> {{ t('action.rerecord') }}</Button>
      </template>
      <Button v-else variant="primary" @click="start"><Mic class="size-5" /> {{ t('action.record') }}</Button>
    </div>

    <p v-if="rec.denied.value" role="alert" class="mt-3 text-small font-medium text-coral-ink">{{ t('more.mic_denied') }}</p>
    <p v-else-if="blob && !rec.recording.value" class="mt-3 text-small text-lime-ink font-medium">{{ t('more.voice_ready') }}</p>
    <p v-else-if="!url && !rec.recording.value" class="mt-3 text-small text-muted">{{ t('more.voice_none') }}</p>
  </div>
</template>
