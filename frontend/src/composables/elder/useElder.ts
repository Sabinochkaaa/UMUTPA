// Общее состояние экрана пожилого: последний ответ poll, язык семьи, очередь
// нажатий «Готово» без сети. Модульный уровень: ElderPage и WhoPage видят одно и то же,
// переход между ними не сбрасывает данные и не показывает «Бір сәт…» заново.
import { computed, reactive, ref } from 'vue'
import { useOnline } from '@vueuse/core'
import { api, ApiError } from '../../api'
import type { ElderEvent, ElderPoll, UiLang } from '../../api/types'
import { i18n } from '../../i18n'
import { localParts, partOfDay, shortTime } from '../../lib/time'

const ACK_KEY = 'umutpa.elder.ackq'
type QueuedAck = { token: string; id: number }

const token = ref('')
const poll = ref<ElderPoll | null>(null)
const badToken = ref(false)
const netFail = ref(false)
/** id события, которое сервер попросил проиграть, а мы ещё не проиграли */
const pendingPlay = ref<number | null>(null)
/** события, закрытые на этом телефоне (ответ сервера мог ещё не дойти) */
const handled = reactive(new Set<number>())

function readQueue(): QueuedAck[] {
  try { return JSON.parse(localStorage.getItem(ACK_KEY) ?? '[]') as QueuedAck[] } catch { return [] }
}
function writeQueue(q: QueuedAck[]) {
  if (q.length) localStorage.setItem(ACK_KEY, JSON.stringify(q))
  else localStorage.removeItem(ACK_KEY)
}
for (const q of readQueue()) handled.add(q.id)

let flushing = false
async function flushQueue() {
  if (flushing) return
  const q = readQueue()
  if (!q.length) return
  flushing = true
  const left: QueuedAck[] = []
  for (const item of q) {
    try {
      await api.elderAck(item.token, item.id)
    } catch (e) {
      // сеть снова пропала — оставляем; 404/409 — событие уже закрыто, выбрасываем
      if (e instanceof ApiError && e.status === 0) left.push(item)
    }
  }
  writeQueue(left)
  flushing = false
}
if (typeof window !== 'undefined') window.addEventListener('online', () => { void flushQueue() })

async function refresh() {
  if (!token.value || badToken.value) return
  try {
    const p = await api.elderPoll(token.value)
    netFail.value = false
    if (p.event?.play && !handled.has(p.event.id)) pendingPlay.value = p.event.id
    poll.value = p
    void flushQueue()
  } catch (e) {
    if (e instanceof ApiError && [401, 403, 404, 422].includes(e.status)) badToken.value = true
    else netFail.value = true
  }
}

function setToken(t: string) {
  if (t === token.value) return
  token.value = t
  poll.value = null
  badToken.value = false
  pendingPlay.value = null
}

/** Событие уже закрыто на сервере (ответ голосом): только прячем его локально. */
function markHandled(id: number) {
  handled.add(id)
  if (pendingPlay.value === id) pendingPlay.value = null
}

/** «Готово»: сразу на сервер, без сети — в очередь (Структура, раздел 9). */
async function ack(id: number): Promise<string | null> {
  handled.add(id)
  if (pendingPlay.value === id) pendingPlay.value = null
  const item = { token: token.value, id }
  if (typeof navigator !== 'undefined' && navigator.onLine === false) {
    writeQueue([...readQueue(), item])
    return null
  }
  try {
    const r = await api.elderAck(token.value, id)
    return r?.time ?? null
  } catch (e) {
    if (e instanceof ApiError && e.status === 0) writeQueue([...readQueue(), item])
    return null
  }
}

const online = useOnline()
/** Интерфейс на языке семьи; для tr/en подписи по-русски. */
const lang = computed<UiLang>(() => {
  const l = poll.value?.language
  if (l === 'kk') return 'kk'
  if (l) return 'ru'
  return (i18n.global.locale.value as UiLang) === 'ru' ? 'ru' : 'kk'
})
/** Язык самой фразы (для голоса браузера) */
const speechLang = computed(() => poll.value?.language ?? lang.value)
const tz = computed(() => poll.value?.tz ?? Intl.DateTimeFormat().resolvedOptions().timeZone)
const activeEvent = computed<ElderEvent | null>(() => {
  const e = poll.value?.event
  return e && !handled.has(e.id) ? e : null
})
const offline = computed(() => !online.value || netFail.value)

function t(key: string, params: Record<string, unknown> = {}) {
  return i18n.global.t(key, params, { locale: lang.value })
}
function te(key: string) {
  return i18n.global.te(key, lang.value)
}

/** «Сенбі, 5 желтоқсан» (+ « · Күндіз») по словарю, в поясе семьи. */
function dateLine(d: Date, withPart = false) {
  const p = localParts(d, tz.value)
  const [, m, day] = p.date.split('-').map(Number)
  let s = `${t(`weekday.${p.weekday}`)}, ${day} ${t(`month.${m}`)}`
  if (withPart) s += ` · ${t(`part.${partOfDay(p.hour)}`)}`
  return s
}
function greeting(d: Date) {
  const part = partOfDay(localParts(d, tz.value).hour)
  return t(`greet.${part === 'night' ? 'evening' : part}`)
}
/** '09:00' → '9:00'; ISO → '9:00' в поясе семьи */
function hm(x: string) {
  return x.includes('T') ? shortTime(localParts(new Date(x), tz.value).time) : shortTime(x)
}
function relationWord(rel: string) {
  if (!rel || rel === 'other') return ''
  const key = `elder.rel.${rel}`
  return te(key) ? t(key) : rel
}

export function useElder() {
  return {
    token, poll, badToken, offline, pendingPlay, activeEvent, lang, speechLang, tz,
    setToken, refresh, ack, markHandled, t, dateLine, greeting, hm, relationWord,
  }
}
