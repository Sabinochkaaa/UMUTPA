// Один вход для всех экранов. VITE_API_MOCK=1 — демо-режим без сервера:
// те же ответы по контракту, данные в localStorage (кабинет и экран пожилого
// в двух вкладках одного браузера видят одно и то же).

import type {
  AuthResult, Card, CodeLogin, Draft, DraftTask, ElderCheck, ElderPoll, ElderVoiceResult, EmailTicket, Family,
  Geo, GeoPatch, Memory, MemoryInput, NeedCode, Report, WhoResult, ScheduleItem, Task, TaskEvent, Today, UiLang, Lang, Voice, VoiceId, LostResult, CompanionMode, CompanionResult, CompanionTurn, Insights, Talk,
} from './types'

import { ApiError } from './errors'
export { ApiError }

export interface NewFamily { elder_name: string; language: Lang; relative_name: string; relation: string; tz: string; ui_language: UiLang; init_data?: string }
export type TaskInput = Omit<Task, 'id' | 'audio_url' | 'phrase' | 'repeat_phrase'> & { phrase?: string }
export type CardInput = Pick<Card, 'name' | 'relation' | 'phrase'> & { photo_url?: string | null }

export interface Api {
  authCode(body: CodeLogin): Promise<AuthResult | WhoResult>
  emailStart(email: string, ui_language: UiLang): Promise<void>
  emailVerify(email: string, code: string): Promise<AuthResult | EmailTicket>
  authTelegram(initData: string): Promise<AuthResult | NeedCode>
  linkTelegram(initData: string, code: string, relation: string): Promise<AuthResult>
  createFamily(body: NewFamily): Promise<AuthResult & { code: string; elder_token: string }>

  family(): Promise<Family>
  /** phone — телефон текущего родственника (me.phone) для кнопки «Позвонить» на экране пожилого. */
  patchFamily(body: Partial<Family> & { ui_language?: UiLang; phone?: string | null; email?: string | null; elder_email?: string | null }): Promise<Family>
  voices(): Promise<Voice[]>
  /** Новая ссылка экрана пожилого: старая перестаёт работать сразу. */
  rotateElderLink(): Promise<Family>
  /** Все данные семьи в JSON (GDPR). */
  exportFamily(): Promise<Record<string, unknown>>
  /** Удалить семью целиком, необратимо. */
  deleteFamily(): Promise<void>
  /** Выйти из семьи; последний родственник — 409 last_relative. */
  leaveFamily(): Promise<void>
  /** Выйти из аккаунта в Telegram: Telegram отвязывается, участник остаётся в семье. */
  logoutTelegram(): Promise<void>

  tasks(): Promise<Task[]>
  task(id: number): Promise<Task & { history: { date: string; status: TaskEvent['status'] | null }[] }>
  createTask(body: TaskInput): Promise<Task>
  patchTask(id: number, body: Partial<TaskInput> & { regenerate_phrase?: boolean }): Promise<Task>
  deleteTask(id: number): Promise<void>
  remindNow(id: number): Promise<TaskEvent>

  createDraft(body: { text?: string; image_data_url?: string }): Promise<Draft>
  draft(id: number): Promise<Draft>
  patchDraft(id: number, body: { tasks?: DraftTask[]; answer?: string }): Promise<Draft>
  confirmDraft(id: number): Promise<Draft & { first_reminder: string | null }>
  rejectDraft(id: number): Promise<Draft>
  previewPhrase(text: string, voice?: VoiceId): Promise<{ audio_url: string | null }>

  today(): Promise<Today>
  schedule(from: string, to: string): Promise<ScheduleItem[]>
  patchEvent(id: number, action: 'done' | 'snooze' | 'ill_call'): Promise<TaskEvent>

  report(period: 'day' | 'week', lang: UiLang): Promise<Report>
  sendReport(period: 'day' | 'week'): Promise<void>

  cards(): Promise<Card[]>
  createCard(body: CardInput): Promise<Card>
  patchCard(id: number, body: Partial<CardInput>): Promise<Card>
  deleteCard(id: number): Promise<void>
  cardVoice(id: number, audio: Blob): Promise<Card>
  myCard(): Promise<Card>
  cardVideo(id: number, video: Blob): Promise<Card>
  deleteCardVideo(id: number): Promise<Card>
  suggestCardPhrase(body: { name: string; relation: string; about: string }): Promise<{ phrase: string }>
  uploadPhoto(file: Blob): Promise<{ url: string }>

  elderPoll(token: string): Promise<ElderPoll>
  elderAck(token: string, eventId: number): Promise<{ time: string }>
  elderSnooze(token: string, eventId: number): Promise<{ until: string; minutes: number }>
  elderVoice(token: string, eventId: number | null, audio: Blob): Promise<ElderVoiceResult>
  elderCheck(token: string): Promise<ElderCheck>
  elderCards(token: string): Promise<Card[]>
  elderMemories(token: string): Promise<Memory[]>
  elderLocation(token: string, body: { lat: number; lng: number; accuracy: number; battery?: number | null; charging?: boolean | null }): Promise<{ enabled: boolean; inside?: boolean | null }>
  geo(): Promise<Geo>
  patchGeo(body: GeoPatch): Promise<Geo>
  memories(): Promise<Memory[]>
  createMemory(body: MemoryInput): Promise<Memory>
  patchMemory(id: number, body: MemoryInput): Promise<Memory>
  deleteMemory(id: number): Promise<void>
  elderSos(token: string): Promise<{ notified: number }>
  elderLost(token: string, body: { lat?: number; lng?: number; accuracy?: number }): Promise<LostResult>
  elderCompanion(token: string, mode: CompanionMode, input: { audio?: Blob; text?: string; history?: CompanionTurn[]; memoryId?: number | null }): Promise<CompanionResult>
  talks(days?: number): Promise<Talk[]>
  insights(lang: UiLang): Promise<Insights>
}

// ---------------------------------------------------------------- HTTP

const TOKEN_KEY = 'umutpa.jwt'
export const auth = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (t: string) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
}

// Токен сотрудника (админ, поликлиника, врач, волонтёр) — отдельный: /api/pro/*
const PRO_TOKEN_KEY = 'umutpa.pro.jwt'
export const proAuth = {
  get: () => localStorage.getItem(PRO_TOKEN_KEY),
  set: (t: string) => localStorage.setItem(PRO_TOKEN_KEY, t),
  clear: () => localStorage.removeItem(PRO_TOKEN_KEY),
}

export async function http<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {}
  const token = path.startsWith('/api/pro/') ? proAuth.get() : auth.get()
  if (token && !path.startsWith('/api/elder/')) headers.Authorization = `Bearer ${token}`
  let payload: BodyInit | undefined
  if (body instanceof FormData) payload = body
  else if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  }
  let res: Response
  try {
    res = await fetch(path, { method, headers, body: payload })
  } catch {
    throw new ApiError(0, 'network')
  }
  const data = res.status === 204 ? undefined : await res.json().catch(() => undefined)
  if (!res.ok) throw new ApiError(res.status, (data as { detail?: string })?.detail ?? res.statusText, data)
  return data as T
}

const form = (field: string, blob: Blob, name: string) => {
  const f = new FormData()
  f.append(field, blob, name)
  return f
}
const ext = (b: Blob) => (b.type.includes('ogg') ? 'ogg' : b.type.includes('mp4') ? 'm4a' : 'webm')

const httpApi: Api = {
  authCode: (body) => http('POST', '/api/auth/code', body),
  emailStart: (email, ui_language) => http('POST', '/api/auth/email/start', { email, ui_language }),
  emailVerify: (email, code) => http('POST', '/api/auth/email/verify', { email, code }),
  authTelegram: (init_data) => http('POST', '/api/auth/telegram', { init_data }),
  linkTelegram: (init_data, code, relation) => http('POST', '/api/auth/telegram/link', { init_data, code, relation }),
  createFamily: (body) => http('POST', '/api/families', body),
  family: () => http('GET', '/api/family'),
  patchFamily: (body) => http('PATCH', '/api/family', body),
  voices: () => http('GET', '/api/voices'),
  rotateElderLink: () => http('POST', '/api/family/elder-link/rotate'),
  exportFamily: () => http('GET', '/api/family/export'),
  deleteFamily: () => http('DELETE', '/api/family'),
  leaveFamily: () => http('DELETE', '/api/family/me'),
  logoutTelegram: () => http('DELETE', '/api/family/me/telegram'),
  tasks: () => http('GET', '/api/tasks'),
  task: (id) => http('GET', `/api/tasks/${id}`),
  createTask: (body) => http('POST', '/api/tasks', body),
  patchTask: (id, body) => http('PATCH', `/api/tasks/${id}`, body),
  deleteTask: (id) => http('DELETE', `/api/tasks/${id}`),
  remindNow: (id) => http('POST', `/api/tasks/${id}/remind-now`),
  createDraft: (body) => http('POST', '/api/drafts', body),
  draft: (id) => http('GET', `/api/drafts/${id}`),
  patchDraft: (id, body) => http('PATCH', `/api/drafts/${id}`, body),
  confirmDraft: (id) => http('POST', `/api/drafts/${id}/confirm`),
  rejectDraft: (id) => http('POST', `/api/drafts/${id}/reject`),
  previewPhrase: (text, voice) => http('POST', '/api/tts/preview', voice ? { text, voice } : { text }),
  today: () => http('GET', '/api/today'),
  schedule: (from, to) => http('GET', `/api/schedule?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`),
  patchEvent: (id, action) => http('PATCH', `/api/events/${id}`, { action }),
  report: (period, lang) => http('GET', `/api/report?period=${period}&lang=${lang}`),
  sendReport: (period) => http('POST', `/api/report/send?period=${period}`),
  cards: () => http('GET', '/api/cards'),
  createCard: (body) => http('POST', '/api/cards', body),
  patchCard: (id, body) => http('PATCH', `/api/cards/${id}`, body),
  deleteCard: (id) => http('DELETE', `/api/cards/${id}`),
  cardVoice: (id, audio) => http('POST', `/api/cards/${id}/voice`, form('audio', audio, `voice.${ext(audio)}`)),
  myCard: () => http('POST', '/api/cards/me'),
  cardVideo: (id, video) => http('POST', `/api/cards/${id}/video`, form('video', video, video.type.includes('webm') ? 'video.webm' : 'video.mp4')),
  deleteCardVideo: (id) => http('DELETE', `/api/cards/${id}/video`),
  suggestCardPhrase: (body) => http('POST', '/api/cards/suggest-phrase', body),
  uploadPhoto: (file) => http('POST', '/api/uploads/photo', form('file', file, 'photo.jpg')),
  elderPoll: (t) => http('GET', `/api/elder/${t}/poll`),
  elderAck: (t, id) => http('POST', `/api/elder/${t}/events/${id}/ack`),
  elderSnooze: (t, id) => http('POST', `/api/elder/${t}/events/${id}/snooze`),
  elderVoice: (t, id, audio) => {
    const f = form('audio', audio, `answer.${ext(audio)}`)
    if (id !== null) f.append('event_id', String(id))
    return http('POST', `/api/elder/${t}/voice`, f)
  },
  elderCheck: (t) => http('GET', `/api/elder/${t}/check?type=med`),
  elderCards: (t) => http('GET', `/api/elder/${t}/cards`),
  elderMemories: (t) => http('GET', `/api/elder/${t}/memories`),
  elderLocation: (t, body) => http('POST', `/api/elder/${t}/location`, body),
  geo: () => http('GET', '/api/geo'),
  patchGeo: (body) => http('PATCH', '/api/geo', body),
  memories: () => http('GET', '/api/memories'),
  createMemory: (body) => http('POST', '/api/memories', body),
  patchMemory: (id, body) => http('PATCH', `/api/memories/${id}`, body),
  deleteMemory: (id) => http('DELETE', `/api/memories/${id}`),
  elderSos: (t) => http('POST', `/api/elder/${t}/sos`),
  elderLost: (t, body) => http('POST', `/api/elder/${t}/lost`, body),
  elderCompanion: (t, mode, input) => {
    const f = input.audio ? form('audio', input.audio, `question.${ext(input.audio)}`) : new FormData()
    f.append('mode', mode)
    if (input.text) f.append('text', input.text)
    if (input.history?.length) f.append('history', JSON.stringify(input.history.slice(-6)))
    if (input.memoryId) f.append('memory_id', String(input.memoryId))
    return http('POST', `/api/elder/${t}/companion`, f)
  },
  talks: (days = 7) => http('GET', `/api/talks?days=${days}`),
  insights: (lang) => http('GET', `/api/insights?lang=${lang}`),
}

export const MOCK = import.meta.env.VITE_API_MOCK === '1'

let impl: Api = httpApi
if (MOCK) impl = (await import('./mock')).mockApi

export const api: Api = new Proxy({} as Api, { get: (_t, k) => impl[k as keyof Api] })
