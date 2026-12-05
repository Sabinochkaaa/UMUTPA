// Звук на телефоне пожилого (ТЗ, «Как это сделать в браузере»):
// одно нажатие «Начать день» проигрывает тихий звук в ЕДИНСТВЕННОМ <audio>,
// включает Wake Lock и запускает опрос. Дальше меняется только src — так iOS
// разрешает звук без нового касания. Если play() отклонён — показываем кнопку.
import { ref, watch } from 'vue'
import { useDocumentVisibility, useWakeLock } from '@vueuse/core'

// 0.1 с тишины, wav
const SILENCE = 'data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEARKwAAIhYAQACABAAZGF0YQAAAAA='

let el: HTMLAudioElement | null = null
const unlocked = ref(false)
const blocked = ref(false)
const speaking = ref(false)

function audio() {
  if (!el) {
    el = new Audio()
    el.preload = 'auto'
    el.addEventListener('playing', () => (speaking.value = true))
    el.addEventListener('ended', () => (speaking.value = false))
    el.addEventListener('pause', () => (speaking.value = false))
  }
  return el
}

/** Короткий мягкий сигнал перед фразой (Web Audio, без файла). */
function chime(): Promise<void> {
  try {
    const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext
    const ctx = new Ctx()
    const t = ctx.currentTime
    for (const [i, f] of [659.25, 880].entries()) {
      const o = ctx.createOscillator()
      const g = ctx.createGain()
      o.type = 'sine'
      o.frequency.value = f
      g.gain.setValueAtTime(0, t + i * 0.18)
      g.gain.linearRampToValueAtTime(0.18, t + i * 0.18 + 0.03)
      g.gain.exponentialRampToValueAtTime(0.001, t + i * 0.18 + 0.5)
      o.connect(g).connect(ctx.destination)
      o.start(t + i * 0.18)
      o.stop(t + i * 0.18 + 0.55)
    }
    return new Promise((r) => setTimeout(() => { ctx.close(); r() }, 750))
  } catch {
    return Promise.resolve()
  }
}

const SPEECH_LANG: Record<string, string> = { kk: 'kk-KZ', ru: 'ru-RU', tr: 'tr-TR', en: 'en-US' }

/** Запасной голос: speechSynthesis браузера, если аудиофайла нет. */
function speakText(text: string, lang: string): Promise<boolean> {
  if (!('speechSynthesis' in window)) return Promise.resolve(false)
  return new Promise((res) => {
    // На устройстве без голоса onend может не прийти: не ждём дольше, чем длится фраза
    const guard = setTimeout(() => { speaking.value = false; res(false) }, 1500 + text.length * 120)
    const done = (ok: boolean) => { clearTimeout(guard); speaking.value = false; res(ok) }
    const u = new SpeechSynthesisUtterance(text)
    u.lang = SPEECH_LANG[lang] ?? 'ru-RU'
    const voices = speechSynthesis.getVoices()
    u.voice = voices.find((v) => v.lang.startsWith(lang)) ?? voices.find((v) => v.lang.startsWith('ru')) ?? null
    u.rate = 0.85
    u.onstart = () => (speaking.value = true)
    u.onend = () => done(true)
    u.onerror = () => done(false)
    speechSynthesis.cancel()
    speechSynthesis.speak(u)
  })
}

export function useAudioUnlock() {
  const wake = useWakeLock()
  const visible = useDocumentVisibility()
  watch(visible, async (v) => {
    if (v === 'visible' && unlocked.value && wake.isSupported.value) {
      try { await wake.request('screen') } catch { /* нет — не страшно */ }
    }
  })

  /** Вызывать только из обработчика нажатия «Начать день». */
  async function unlock() {
    const a = audio()
    a.src = SILENCE
    try {
      await a.play()
      blocked.value = false
    } catch {
      blocked.value = true
    }
    if ('speechSynthesis' in window) speechSynthesis.speak(new SpeechSynthesisUtterance(''))
    if (wake.isSupported.value) {
      try { await wake.request('screen') } catch { /* нет — не страшно */ }
    }
    unlocked.value = true
  }

  /** Сигнал + фраза. Файл, если есть; иначе голос браузера. false — звук заблокирован. */
  async function play(opts: { url: string | null; text: string; lang: string; chime?: boolean }): Promise<boolean> {
    if (opts.chime !== false) await chime()
    if (opts.url) {
      const a = audio()
      a.src = opts.url
      try {
        await a.play()
        blocked.value = false
        return true
      } catch {
        blocked.value = true
        return false
      }
    }
    const ok = await speakText(opts.text, opts.lang)
    return ok
  }

  function stop() {
    el?.pause()
    if ('speechSynthesis' in window) speechSynthesis.cancel()
  }

  return { unlocked, blocked, speaking, wakeActive: wake.isActive, unlock, play, stop }
}
