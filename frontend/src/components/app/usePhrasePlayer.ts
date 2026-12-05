// «Тыңдау»: озвучка фразы сервером (api.previewPhrase), иначе голос браузера на языке пожилого.
import { ref } from 'vue'
import { api } from '../../api'

const SPEECH_LANG: Record<string, string> = { kk: 'kk-KZ', ru: 'ru-RU', tr: 'tr-TR', en: 'en-US' }
let current: HTMLAudioElement | null = null

export function usePhrasePlayer() {
  const loading = ref(false)
  const playing = ref(false)

  function stop() {
    current?.pause()
    current = null
    if ('speechSynthesis' in window) speechSynthesis.cancel()
    playing.value = false
  }

  function speak(text: string, lang: string) {
    if (!('speechSynthesis' in window)) return
    const u = new SpeechSynthesisUtterance(text)
    u.lang = SPEECH_LANG[lang] ?? 'ru-RU'
    const voices = speechSynthesis.getVoices()
    u.voice = voices.find((v) => v.lang.startsWith(lang)) ?? voices.find((v) => v.lang.startsWith('ru')) ?? null
    u.rate = 0.85
    u.onend = u.onerror = () => (playing.value = false)
    speechSynthesis.cancel()
    playing.value = true
    speechSynthesis.speak(u)
  }

  async function play(text: string, lang: string, audioUrl?: string | null) {
    if (playing.value) { stop(); return }
    stop()
    let url = audioUrl ?? null
    if (!url) {
      loading.value = true
      try { url = (await api.previewPhrase(text)).audio_url } catch { url = null } finally { loading.value = false }
    }
    if (url) {
      const a = new Audio(url)
      current = a
      a.onended = a.onpause = () => (playing.value = false)
      try { playing.value = true; await a.play(); return } catch { playing.value = false }
    }
    speak(text, lang)
  }

  return { loading, playing, play, stop }
}
