<script setup lang="ts">
// Экран пожилого (Структура и контент, раздел 3). Один адрес, состояния сменяют друг друга:
// Старт → Ожидание ⇄ Напоминание → Слушаю → Готово / Позже / Не разобрал.
// Новое напоминание из poll заменяет любой экран.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Home, Phone } from 'lucide-vue-next'
import { api } from '../../api'
import type { Card, ElderEvent, ElderVoiceResult } from '../../api/types'
import { useAudioUnlock } from '../../composables/useAudioUnlock'
import { usePolling } from '../../composables/usePolling'
import { useRecorder } from '../../composables/useRecorder'
import { useElder } from '../../composables/elder/useElder'
import { useElderShell } from '../../composables/elder/useElderShell'
import { useElderGeo } from '../../composables/elder/useElderGeo'
import { localParts, shortTime } from '../../lib/time'
import StartScreen from '../../components/elder/StartScreen.vue'
import IdleScreen from '../../components/elder/IdleScreen.vue'
import ReminderScreen from '../../components/elder/ReminderScreen.vue'
import ListenScreen from '../../components/elder/ListenScreen.vue'
import DoneScreen from '../../components/elder/DoneScreen.vue'
import MessageScreen from '../../components/elder/MessageScreen.vue'
import ElderButton from '../../components/elder/ElderButton.vue'

type Screen = 'start' | 'idle' | 'reminder' | 'listening' | 'processing' | 'done' | 'snoozed' | 'check' | 'sos'

const route = useRoute()
const router = useRouter()
const elder = useElder()
const { poll, badToken, activeEvent, pendingPlay, speechLang, tz, t } = elder
const audio = useAudioUnlock()
const rec = useRecorder({ maxMs: 8000, silenceMs: 1500 })

useElderShell()
elder.setToken(String(route.params.token))
watch(() => route.params.token, (tok) => { if (tok) { elder.setToken(String(tok)); void elder.refresh() } })
usePolling(elder.refresh, 10_000)

// После «Кто это?» звук уже разблокирован — второй раз «Күнді бастау» не нужен
const screen = ref<Screen>(audio.unlocked.value ? 'idle' : 'start')
// Карта: семья включила — экран присылает местоположение (разрешение после первого касания)
const geo = useElderGeo(computed(() => !!poll.value?.geo), elder.token, computed(() => audio.unlocked.value))
const current = ref<ElderEvent | null>(null)
const note = ref('')
const needTap = ref(false)
const doneInfo = ref({ title: '', time: '' })
const message = ref('')
const loadingMsg = ref(false)

// ---------------------------------------------------------------- звук

async function say(url: string | null, text: string, chime = false) {
  if (!text && !url) return
  const ok = await audio.play({ url, text, lang: speechLang.value, chime })
  if (!ok && url) needTap.value = true
}

async function playEvent(ev: ElderEvent) {
  if (pendingPlay.value === ev.id) pendingPlay.value = null
  needTap.value = false
  const ok = await audio.play({ url: ev.audio_url, text: ev.phrase, lang: speechLang.value })
  // показываем «Тыңдау үшін басыңыз», только если это всё ещё то же напоминание
  if (!ok && current.value?.id === ev.id && screen.value === 'reminder') needTap.value = true
}

// ---------------------------------------------------------------- напоминания из poll

let doneTimer: ReturnType<typeof setTimeout> | undefined

function showReminder(ev: ElderEvent) {
  clearTimeout(doneTimer)
  const isNew = current.value?.id !== ev.id
  current.value = ev
  if (isNew) { note.value = ''; needTap.value = false }
  if (screen.value === 'listening') rec.cancel()
  screen.value = 'reminder'
}

function onPoll() {
  const ev = activeEvent.value
  if (screen.value === 'start') {
    // Страницу перезагрузили, а напоминание уже идёт: показываем его сразу.
    // Звук браузер разрешит только после касания — крупная кнопка «Тыңдау үшін басыңыз».
    if (ev) { showReminder(ev); needTap.value = true }
    return
  }
  if (!ev) {
    // напоминание закрыли с другой стороны (родственник, «пропущено» истекло)
    if (screen.value === 'reminder') { screen.value = 'idle'; current.value = null }
    return
  }
  const wantsPlay = pendingPlay.value === ev.id
  const same = ev.id === current.value?.id
  if (screen.value === 'reminder') {
    if (same) current.value = ev
    else showReminder(ev)
  } else if (screen.value === 'listening' || screen.value === 'processing' || screen.value === 'done') {
    // идёт ответ или похвала: прерываем только ради другого напоминания, которое просит звук
    if (same || !wantsPlay) return
    showReminder(ev)
  } else {
    showReminder(ev) // ожидание, «позже», проверка, «нужна помощь»
  }
  if (wantsPlay && screen.value === 'reminder') void playEvent(ev)
}
watch(poll, onPoll)

// «Через 10 минут: …» и «через 5 минут: …» — голосом, один раз на ключ, только на экране ожидания
const SOON_KEY = 'umutpa.soon'
function announced(): string[] {
  try { return JSON.parse(localStorage.getItem(SOON_KEY) || '[]') } catch { return [] }
}
watch([() => poll.value?.soon?.key, screen], ([key]) => {
  const s = poll.value?.soon
  if (!key || !s || screen.value !== 'idle' || !audio.unlocked.value) return
  const seen = announced()
  if (seen.includes(key)) return
  localStorage.setItem(SOON_KEY, JSON.stringify([...seen, key].slice(-30)))
  void say(s.audio_url, s.text, true)
})

// ---------------------------------------------------------------- действия

async function start() {
  // окно «разрешить геопозицию» iPhone показывает только прямо в касании — до любого await
  geo.request()
  await audio.unlock()
  const ev = activeEvent.value
  if (ev) {
    showReminder(ev)
    void playEvent(ev)
  } else {
    screen.value = 'idle'
    void elder.refresh()
  }
}

function goIdle() {
  clearTimeout(doneTimer)
  audio.stop()
  note.value = ''
  message.value = ''
  screen.value = 'idle'
  current.value = null
  onPoll() // если ждёт следующее напоминание — сразу его
}

function showDone(ev: ElderEvent, time?: string | null) {
  doneInfo.value = { title: ev.title, time: time ?? shortTime(localParts(new Date(), tz.value).time) }
  screen.value = 'done'
  clearTimeout(doneTimer)
  doneTimer = setTimeout(goIdle, 8000)
}

async function done() {
  const ev = current.value
  if (!ev) return
  if (!audio.unlocked.value) void audio.unlock() // касание: дальше напоминания зазвучат сами
  audio.stop()
  showDone(ev)
  const time = await elder.ack(ev.id)
  if (time && screen.value === 'done') doneInfo.value.time = shortTime(time)
}

async function again() {
  if (!current.value) return
  if (!audio.unlocked.value) await audio.unlock()
  note.value = ''
  void playEvent(current.value)
}

let cancelled = false
async function voice() {
  const ev = current.value
  if (!ev) return
  audio.stop()
  note.value = ''
  if (rec.denied.value) { note.value = t('elder.no_mic'); return }
  cancelled = false
  screen.value = 'listening'
  const blob = await rec.record()
  if (screen.value !== 'listening') return // пришло другое напоминание
  if (cancelled) { screen.value = 'reminder'; return }
  if (!blob) { screen.value = 'reminder'; note.value = t('elder.no_mic'); return }
  screen.value = 'processing'
  try {
    const r = await api.elderVoice(elder.token.value, ev.id, blob)
    if (screen.value === 'processing') applyVoice(r, ev)
  } catch {
    if (screen.value === 'processing') { screen.value = 'reminder'; note.value = t('elder.unclear') }
  }
}

function cancelListen() {
  cancelled = true
  rec.cancel()
  screen.value = 'reminder'
}

function applyVoice(r: ElderVoiceResult, ev: ElderEvent) {
  const answer = r.answer?.trim() ?? ''
  switch (r.screen) {
    case 'done':
      elder.markHandled(ev.id) // сервер уже отметил по голосу
      showDone(ev)
      break
    case 'snoozed':
      message.value = answer || t('elder.snoozed', { n: 15 })
      current.value = null
      screen.value = 'snoozed'
      break
    case 'check':
      message.value = answer
      screen.value = 'check'
      break
    case 'idle':
      goIdle()
      return
    default:
      screen.value = 'reminder'
      note.value = answer || t('elder.unclear')
  }
  void say(r.answer_audio_url, answer)
}

async function check() {
  screen.value = 'check'
  message.value = ''
  loadingMsg.value = true
  try {
    const r = await api.elderCheck(elder.token.value)
    if (screen.value !== 'check') return
    message.value = r.text
    void say(r.audio_url, r.text)
  } catch {
    if (screen.value === 'check') message.value = t('error.network')
  } finally {
    loadingMsg.value = false
  }
}

const sosNobody = ref(false)
async function sos() {
  try {
    const { notified } = await api.elderSos(elder.token.value)
    sosNobody.value = notified === 0
    message.value = notified ? t('elder.sos_sent') : t('elder.sos_nobody')
    screen.value = 'sos'
  } catch {
    message.value = t('error.network')
    screen.value = 'sos'
  }
}

function who(id?: number) {
  audio.stop()
  void router.push({ path: `/e/${elder.token.value}/who`, query: id ? { c: String(id) } : {} })
}

function lost() {
  audio.stop()
  void router.push(`/e/${elder.token.value}/lost`)
}

function companion(m: 'ask' | 'talk') {
  audio.stop()
  void router.push({ path: `/e/${elder.token.value}/talk`, query: { m } })
}

function about() {
  audio.stop()
  void router.push(`/e/${elder.token.value}/me`)
}

// «Таныйсыз ба?»: каждый день — другой человек; сначала те, кто записал кружок
const faces = ref<Card[]>([])
async function loadFaces() {
  try {
    const list = await api.elderCards(elder.token.value)
    const withVideo = list.filter((c) => c.video_url)
    faces.value = withVideo.length ? withVideo : list.filter((c) => c.photo_url)
  } catch { /* без лиц главный экран тот же */ }
}
void loadFaces()
const faceTimer = window.setInterval(loadFaces, 10 * 60_000)
onBeforeUnmount(() => window.clearInterval(faceTimer))
const face = computed(() => {
  const n = faces.value.length
  if (!n) return null
  const day = Math.floor((Date.now() + 6 * 3600_000) / 86_400_000)
  return faces.value[day % n]
})

const callHref = computed(() => (poll.value?.call ? `tel:${poll.value.call.phone}` : undefined))

onBeforeUnmount(() => {
  clearTimeout(doneTimer)
  if (rec.recording.value) { cancelled = true; rec.cancel() }
})
</script>

<template>
  <!-- неверная ссылка: язык семьи неизвестен, поэтому оба текста -->
  <div v-if="badToken" class="flex min-h-dvh items-center bg-elder">
    <div class="mx-auto w-full max-w-[480px] px-6 py-12 text-ink">
      <img src="/icons/shield.webp" alt="" width="96" height="96" class="mx-bounce size-24" aria-hidden="true" />
      <p lang="kk" class="mt-6 text-elder-phrase font-semibold">Сілтеме жұмыс істемейді. Туыстарыңыздан жаңасын сұраңыз.</p>
      <p lang="ru" class="mt-6 text-elder-body text-muted">Ссылка не работает. Попросите родственника прислать новую.</p>
    </div>
  </div>

  <!-- первая загрузка -->
  <div v-else-if="!poll" class="flex min-h-dvh items-center justify-center bg-elder px-6">
    <p class="animate-shimmer text-elder-title text-ink" role="status">{{ t('elder.processing') }}</p>
  </div>

  <StartScreen v-else-if="screen === 'start'" @start="start" />

  <ReminderScreen
    v-else-if="screen === 'reminder' && current"
    :event="current"
    :note="note"
    :need-tap="needTap"
    @done="done"
    @again="again"
    @voice="voice"
    @tap="again"
  />

  <ListenScreen
    v-else-if="screen === 'listening' || screen === 'processing'"
    :mode="screen"
    :level="rec.level.value"
    @cancel="cancelListen"
  />

  <DoneScreen v-else-if="screen === 'done'" :title="doneInfo.title" :time="doneInfo.time" @ok="goIdle" />

  <MessageScreen v-else-if="screen === 'snoozed'" icon="bell" :text="message">
    <template #actions>
      <ElderButton variant="ink" @click="goIdle">{{ t('common.ok') }}</ElderButton>
    </template>
  </MessageScreen>

  <MessageScreen
    v-else-if="screen === 'check'"
    icon="pill"
    :title="t('elder.check_med')"
    :text="loadingMsg ? t('elder.processing') : message"
  >
    <template #actions>
      <ElderButton v-if="poll.call" variant="ink" :icon="Phone" :href="callHref">{{ t('elder.call', { name: poll.call.name }) }}</ElderButton>
      <ElderButton :icon="Home" @click="goIdle">{{ t('elder.home') }}</ElderButton>
    </template>
  </MessageScreen>

  <MessageScreen v-else-if="screen === 'sos'" icon="heart" :title="t('elder.sos')" :text="message">
    <template #actions>
      <ElderButton v-if="sosNobody" variant="ink" :icon="Phone" href="tel:112">{{ t('elder.call_112') }}</ElderButton>
      <ElderButton v-if="poll.call" variant="ink" :icon="Phone" :href="callHref">{{ t('elder.call', { name: poll.call.name }) }}</ElderButton>
      <ElderButton :icon="Home" @click="goIdle">{{ t('elder.home') }}</ElderButton>
    </template>
  </MessageScreen>

  <IdleScreen v-else :face="face" :geo="geo.state.value" @geo="geo.request" @check="check" @who="who" @about="about" @sos="sos" @lost="lost" @companion="companion" />
</template>
