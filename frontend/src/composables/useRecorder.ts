// Запись голоса: до maxMs, остановка после silenceMs тишины (у пожилого 8 с и 1,5 с).
import { ref } from 'vue'

export function useRecorder(opts: { maxMs?: number; silenceMs?: number } = {}) {
  const recording = ref(false)
  const denied = ref(false)
  const level = ref(0)
  let stopFn: (() => void) | null = null
  let cancelled = false

  async function record(): Promise<Blob | null> {
    let stream: MediaStream
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    } catch {
      denied.value = true
      return null
    }
    denied.value = false
    cancelled = false
    const mime = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/ogg'].find((m) => MediaRecorder.isTypeSupported?.(m))
    const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined)
    const chunks: Blob[] = []
    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data)

    // тишина: анализатор громкости
    let ctx: AudioContext | null = null
    let raf = 0
    if (opts.silenceMs) {
      ctx = new AudioContext()
      const an = ctx.createAnalyser()
      an.fftSize = 512
      ctx.createMediaStreamSource(stream).connect(an)
      const buf = new Uint8Array(an.fftSize)
      let quietSince = 0
      let heard = false
      const loop = () => {
        an.getByteTimeDomainData(buf)
        let peak = 0
        for (const v of buf) peak = Math.max(peak, Math.abs(v - 128))
        level.value = Math.min(1, peak / 64)
        const now = performance.now()
        if (peak > 10) { heard = true; quietSince = 0 } else if (heard) {
          quietSince ||= now
          if (now - quietSince > opts.silenceMs!) { stop(); return }
        }
        raf = requestAnimationFrame(loop)
      }
      raf = requestAnimationFrame(loop)
    }

    const done = new Promise<Blob | null>((res) => {
      rec.onstop = () => {
        cancelAnimationFrame(raf)
        ctx?.close()
        stream.getTracks().forEach((t) => t.stop())
        recording.value = false
        level.value = 0
        res(cancelled ? null : new Blob(chunks, { type: rec.mimeType || 'audio/webm' }))
      }
    })
    const timer = setTimeout(() => stop(), opts.maxMs ?? 8000)
    function stop() {
      clearTimeout(timer)
      if (rec.state !== 'inactive') rec.stop()
    }
    stopFn = stop
    rec.start()
    recording.value = true
    return done
  }

  function stop() { stopFn?.() }
  function cancel() { cancelled = true; stopFn?.() }

  return { recording, denied, level, record, stop, cancel }
}
