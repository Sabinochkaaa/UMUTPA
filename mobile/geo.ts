// Где сейчас близкий: телефон сам отправляет точку родным — раз в минуту или если человек
// сдвинулся больше чем на 100 м. Разрешение спрашивает система при первом запуске экрана близкого.
// Работает, пока приложение открыто (экран близкого и так не гаснет).
import { API } from "./config"

const MIN_GAP = 60_000
const MOVED_M = 100
let watch: GeoWatch | null = null
let last: { lat: number, lng: number, at: number } | null = null

export const geoState = signal<"" | "ok" | "denied" | "unavailable">("")

const meters = (a: { lat: number, lng: number }, b: { lat: number, lng: number }) => {
  const r = Math.PI / 180
  const x = Math.sin((b.lat - a.lat) * r / 2) ** 2
    + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin((b.lng - a.lng) * r / 2) ** 2
  return 2 * 6371000 * Math.asin(Math.sqrt(x))
}

async function send(token: string, pos: GeoPosition) {
  geoState.value = "ok"
  const p = { lat: pos.latitude, lng: pos.longitude }
  const now = Date.now()
  if (last && now - last.at < MIN_GAP && meters(last, p) < MOVED_M) return
  last = { ...p, at: now }
  try {
    const res = await fetch(`${API}/api/elder/${token}/location`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...p, accuracy: Math.round(pos.accuracy || 0) }),
    })
    // 200 и {enabled:false} — семья выключила карту: не тратим батарею
    if (res.status === 200 && res.json<{ enabled: boolean }>().enabled === false) stopGeo()
    else if (res.status === 404) stopGeo()
  } catch { /* нет сети — следующая точка через минуту */ }
}

export function startGeo(token: string) {
  if (!Geolocation.supported || watch) return
  Geolocation.watch((pos) => { void send(token, pos) }, { highAccuracy: true })
    .then((w) => { if (watch) w.stop(); else watch = w })
    .catch((e) => {
      geoState.value = (e as Error).message === "denied" ? "denied" : "unavailable"
      console.log(`[geo] ${(e as Error).message}`)
    })
}

export function stopGeo() {
  watch?.stop()
  watch = null
}
