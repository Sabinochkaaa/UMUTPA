// Экран близкого присылает местоположение, если семья включила карту.
// Не чаще раза в минуту (или сразу, если сдвинулся больше чем на 100 м), с зарядом телефона.
// Разрешение браузер спрашивает прямо в касании «Күнді бастау» (или «Рұқсат беру»): иначе iPhone
// может не показать окно. Состояние видно на экране: если доступа нет, близкий видит, что нажать.
import { onBeforeUnmount, ref, watch, type Ref } from 'vue'
import { api } from '../../api'

type BatteryLike = { level: number; charging: boolean }
const MIN_GAP = 60_000
const MOVED_M = 100

function meters(a: GeolocationCoordinates, b: { lat: number; lng: number }) {
  const r = Math.PI / 180
  const x = (b.lng - a.longitude) * r * Math.cos(((a.latitude + b.lat) / 2) * r)
  const y = (b.lat - a.latitude) * r
  return Math.sqrt(x * x + y * y) * 6_371_000
}

/** off — карта выключена; asking — ждём ответа; ok — точки уходят; denied — доступ запрещён;
 *  unavailable — браузер не умеет (встроенный браузер WhatsApp/Instagram) или нет сигнала. */
export type GeoState = 'off' | 'asking' | 'ok' | 'denied' | 'unavailable'

/** Встроенный браузер мессенджера: геопозицию там часто не дают — лучше открыть в Safari/Chrome. */
export const inAppBrowser = () => /WhatsApp|Instagram|FBAN|FBAV|Telegram|Line\/|MicroMessenger/i.test(navigator.userAgent)

export function useElderGeo(enabled: Ref<boolean>, token: Ref<string>, started: Ref<boolean>) {
  const state = ref<GeoState>('off')
  let watchId: number | null = null
  let last: { lat: number; lng: number; at: number } | null = null
  let battery: BatteryLike | null = null

  async function send(c: GeolocationCoordinates) {
    state.value = 'ok'
    const now = Date.now()
    if (last && now - last.at < MIN_GAP && meters(c, last) < MOVED_M) return
    last = { lat: c.latitude, lng: c.longitude, at: now }
    try {
      await api.elderLocation(token.value, {
        lat: c.latitude, lng: c.longitude, accuracy: Math.round(c.accuracy || 0),
        battery: battery ? Math.round(battery.level * 100) : null, charging: battery ? battery.charging : null,
      })
    } catch { /* нет сети — следующая точка придёт через минуту */ }
  }

  function fail(e: GeolocationPositionError) {
    // 1 — запрещено; 2/3 — нет сигнала или долго: следим дальше, но показываем, что точки нет
    if (e.code === 1) { state.value = 'denied'; stop() } else if (state.value !== 'ok') state.value = 'unavailable'
  }

  /** Спросить разрешение прямо сейчас — вызывать ТОЛЬКО из обработчика касания. */
  function request() {
    if (!enabled.value) return
    if (!navigator.geolocation) { state.value = 'unavailable'; return }
    state.value = 'asking'
    navigator.geolocation.getCurrentPosition((p) => { void send(p.coords); start() }, fail,
      { enableHighAccuracy: true, maximumAge: 30_000, timeout: 30_000 })
  }

  function start() {
    if (!navigator.geolocation) { state.value = 'unavailable'; return }
    if (watchId !== null) return
    const nav = navigator as Navigator & { getBattery?: () => Promise<BatteryLike> }
    nav.getBattery?.().then((b) => { battery = b }).catch(() => {})
    if (state.value !== 'ok') state.value = 'asking'
    watchId = navigator.geolocation.watchPosition((p) => void send(p.coords), fail, {
      enableHighAccuracy: true, maximumAge: 30_000, timeout: 60_000,
    })
  }
  function stop() {
    if (watchId !== null) navigator.geolocation.clearWatch(watchId)
    watchId = null
  }

  // запускаем, когда семья включила карту и близкий уже коснулся экрана
  // (или разрешение уже выдано раньше — тогда и без касания)
  async function sync() {
    if (!enabled.value) { stop(); state.value = 'off'; return }
    if (started.value) { start(); return }
    try {
      const st = await navigator.permissions?.query({ name: 'geolocation' as PermissionName })
      if (st?.state === 'granted') start()
      else if (st?.state === 'denied') state.value = 'denied'
    } catch { /* Safari без permissions API — ждём касания */ }
  }
  watch([enabled, started], () => void sync(), { immediate: true })
  onBeforeUnmount(stop)
  return { state, request }
}
