<script setup lang="ts">
// Видео-кружок прямо на сайте: фронтальная камера в круге, до 15 секунд, просмотр, «Переснять» / «Сохранить».
// Нет камеры или MediaRecorder (старый браузер, запрет доступа) — загрузка файлом.
import { computed, onBeforeUnmount, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { Camera, Circle, Play, RotateCcw, Square, Trash2, Upload } from 'lucide-vue-next'
import { haptic } from '../../composables/useTelegram'
import Button from '../ui/Button.vue'
import ErrorText from '../ui/ErrorText.vue'

const props = defineProps<{ existingUrl: string | null; poster?: string | null; phrase?: string; busy?: boolean }>()
const emit = defineEmits<{ save: [blob: Blob]; remove: [] }>()
const { t } = useI18n()

const MAX = 15
const MIN = 3
type State = 'idle' | 'live' | 'recording' | 'review'
const state = ref<State>('idle')
const error = ref<string | null>(null)
const seconds = ref(0)
const liveEl = ref<HTMLVideoElement | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const recorded = ref<Blob | null>(null)
const recordedUrl = ref<string | null>(null)
const playEl = ref<HTMLVideoElement | null>(null)
const paused = ref(true)
function toggle() {
  const v = playEl.value
  if (!v) return
  if (v.paused) { v.muted = false; void v.play().catch(() => {}) } else v.pause()
}

let stream: MediaStream | null = null
let recorder: MediaRecorder | null = null
let chunks: Blob[] = []
let timer: number | undefined
let started = 0

const supported = typeof navigator !== 'undefined' && !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== 'undefined'

function pickMime(): string {
  // Safari пишет mp4, Chrome и Android — webm; сервер принимает оба
  const list = ['video/mp4;codecs=avc1,mp4a.40.2', 'video/mp4', 'video/webm;codecs=vp9,opus', 'video/webm;codecs=vp8,opus', 'video/webm']
  return list.find((m) => MediaRecorder.isTypeSupported?.(m)) ?? ''
}

async function openCamera() {
  error.value = null
  if (!supported) { error.value = t('circle.no_camera'); return }
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 640 } },
      audio: { echoCancellation: true, noiseSuppression: true },
    })
  } catch {
    error.value = t('circle.no_camera')
    haptic.error()
    return
  }
  state.value = 'live'
  requestAnimationFrame(() => {
    if (liveEl.value && stream) {
      liveEl.value.srcObject = stream
      void liveEl.value.play().catch(() => {})
    }
  })
}

function stopStream() {
  stream?.getTracks().forEach((tr) => tr.stop())
  stream = null
}

function start() {
  if (!stream) return
  const mime = pickMime()
  chunks = []
  try {
    recorder = new MediaRecorder(stream, { ...(mime ? { mimeType: mime } : {}), videoBitsPerSecond: 1_000_000, audioBitsPerSecond: 64_000 })
  } catch {
    error.value = t('circle.no_camera')
    return
  }
  recorder.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data) }
  recorder.onstop = finish
  recorder.start(250)
  started = performance.now()
  seconds.value = 0
  state.value = 'recording'
  haptic.select()
  timer = window.setInterval(() => {
    seconds.value = Math.min(MAX, (performance.now() - started) / 1000)
    if (seconds.value >= MAX) stop()
  }, 100)
}

function stop() {
  window.clearInterval(timer)
  if (recorder && recorder.state !== 'inactive') recorder.stop()
}

function finish() {
  const took = (performance.now() - started) / 1000
  const type = recorder?.mimeType || chunks[0]?.type || 'video/webm'
  recorder = null
  stopStream()
  if (took < MIN) {
    error.value = t('circle.too_short')
    state.value = 'idle'
    return
  }
  recorded.value = new Blob(chunks, { type: type.split(';')[0] })
  if (recordedUrl.value) URL.revokeObjectURL(recordedUrl.value)
  recordedUrl.value = URL.createObjectURL(recorded.value)
  state.value = 'review'
}

function retake() {
  recorded.value = null
  if (recordedUrl.value) URL.revokeObjectURL(recordedUrl.value)
  recordedUrl.value = null
  void openCamera()
}

function save() {
  if (recorded.value) emit('save', recorded.value)
}

function onFile(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0]
  ;(e.target as HTMLInputElement).value = ''
  if (file) emit('save', file)
}

// после успешного сохранения родитель присылает новый existingUrl — сбрасываем запись
function reset() {
  recorded.value = null
  if (recordedUrl.value) URL.revokeObjectURL(recordedUrl.value)
  recordedUrl.value = null
  state.value = 'idle'
}
defineExpose({ reset, openCamera })

// кольцо прогресса вокруг круга
const R = 48
const C = 2 * Math.PI * R
const dash = computed(() => C * (1 - seconds.value / MAX))

onBeforeUnmount(() => {
  window.clearInterval(timer)
  if (recorder && recorder.state !== 'inactive') { recorder.onstop = null; recorder.stop() }
  stopStream()
  if (recordedUrl.value) URL.revokeObjectURL(recordedUrl.value)
})
</script>

<template>
  <div>
    <div class="relative mx-auto aspect-square w-56 max-w-full">
      <!-- живая камера: зеркально, как в Telegram -->
      <video v-if="state === 'live' || state === 'recording'" ref="liveEl" muted playsinline autoplay
        class="size-full -scale-x-100 rounded-full bg-ink object-cover" aria-hidden="true" />
      <button v-else-if="(state === 'review' && recordedUrl) || existingUrl" type="button" class="relative size-full" :aria-label="t('common.listen')" @click="toggle">
        <video ref="playEl" :key="state === 'review' ? recordedUrl! : existingUrl!" :src="state === 'review' ? recordedUrl! : existingUrl!" :poster="state === 'review' ? undefined : poster ?? undefined"
          playsinline preload="metadata" :autoplay="state === 'review'" class="size-full rounded-full bg-surface-2 object-cover"
          @play="paused = false" @pause="paused = true" @ended="paused = true" />
        <span v-if="paused" class="absolute inset-0 m-auto grid size-16 place-items-center rounded-full bg-ink/55 text-white" aria-hidden="true">
          <Play class="size-8 translate-x-0.5 fill-current" />
        </span>
      </button>
      <button v-else type="button" class="press flex size-full flex-col items-center justify-center gap-2 rounded-full border-2 border-dashed border-line bg-surface-2 text-muted" @click="openCamera">
        <Camera class="size-10" aria-hidden="true" />
        <span class="text-small font-semibold">{{ t('circle.start') }}</span>
      </button>
      <svg v-if="state === 'recording'" class="pointer-events-none absolute inset-0 size-full -rotate-90" viewBox="0 0 100 100" aria-hidden="true">
        <circle cx="50" cy="50" :r="R" fill="none" stroke="currentColor" stroke-width="3" class="text-coral-ink" :stroke-dasharray="C" :stroke-dashoffset="dash" stroke-linecap="round" />
      </svg>
      <span v-if="state === 'recording'" class="absolute top-3 left-1/2 -translate-x-1/2 rounded-full bg-coral px-3 py-1 text-caption font-semibold text-coral-ink tabular" role="status">
        ● {{ Math.floor(seconds) }} / {{ MAX }}
      </span>
    </div>

    <div v-if="(state === 'live' || state === 'recording') && phrase" class="mt-4 rounded-tile bg-indigo-soft px-4 py-3 text-center">
      <p class="text-caption font-semibold text-primary">{{ t('circle.say') }}</p>
      <p class="mt-1 text-body">{{ phrase }}</p>
    </div>
    <p v-if="state === 'idle' || state === 'live'" class="mt-3 text-center text-small text-muted">{{ t('circle.tips') }}</p>

    <div class="mt-4 flex flex-wrap justify-center gap-3">
      <template v-if="state === 'idle'">
        <Button v-if="supported" size="sm" :loading="busy" @click="openCamera"><Camera class="size-5" /> {{ existingUrl ? t('circle.retake') : t('circle.start') }}</Button>
        <Button variant="ghost" size="sm" :disabled="busy" @click="fileInput?.click()"><Upload class="size-5" /> {{ t('circle.file') }}</Button>
        <Button v-if="existingUrl" variant="ghost" size="sm" :disabled="busy" @click="emit('remove')"><Trash2 class="size-5" /> {{ t('card.video_delete') }}</Button>
      </template>
      <Button v-else-if="state === 'live'" variant="danger" @click="start"><Circle class="size-5 fill-current" /> {{ t('circle.record') }}</Button>
      <Button v-else-if="state === 'recording'" variant="danger" @click="stop"><Square class="size-5 fill-current" /> {{ t('circle.stop') }}</Button>
      <template v-else-if="state === 'review'">
        <Button variant="secondary" size="sm" :disabled="busy" @click="retake"><RotateCcw class="size-5" /> {{ t('circle.retake') }}</Button>
        <Button size="sm" :loading="busy" @click="save">{{ busy ? t('circle.uploading') : t('circle.save') }}</Button>
      </template>
    </div>
    <input ref="fileInput" type="file" accept="video/mp4,video/webm,video/quicktime,video/*" capture="user" class="sr-only" tabindex="-1" aria-hidden="true" @change="onFile" />
    <ErrorText :text="error" />
  </div>
</template>
