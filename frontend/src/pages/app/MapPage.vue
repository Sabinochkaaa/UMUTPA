<script setup lang="ts">
// Карта: где сейчас близкий, путь за 12 часов, домашняя зона. Вышел за круг — семья получает тревогу.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { BatteryMedium, ExternalLink, Home, LocateFixed, MapPin } from 'lucide-vue-next'
import { api } from '../../api'
import type { Geo } from '../../api/types'
import { useSession } from '../../stores/session'
import { usePolling } from '../../composables/usePolling'
import { haptic } from '../../composables/useTelegram'
import Button from '../../components/ui/Button.vue'
import Chip from '../../components/ui/Chip.vue'
import ErrorText from '../../components/ui/ErrorText.vue'
import Skeleton from '../../components/ui/Skeleton.vue'
import BackHeader from '../../components/people/BackHeader.vue'

const { t } = useI18n()
const session = useSession()
const name = computed(() => session.family?.elder_name ?? '')

const geo = ref<Geo | null>(null)
const error = ref<string | null>(null)
const busy = ref(false)
const address = ref('')
const addressSaved = ref(false)
async function load() {
  try {
    const first = !geo.value
    geo.value = await api.geo()
    if (first) address.value = geo.value.home_address ?? ''
    error.value = null
  } catch {
    error.value = t('more.load_error')
  }
}
onMounted(load)
usePolling(load, 30_000)

async function patch(body: Parameters<typeof api.patchGeo>[0]) {
  busy.value = true
  error.value = null
  try {
    geo.value = await api.patchGeo(body)
    haptic.success()
  } catch {
    error.value = t('error.save')
  } finally {
    busy.value = false
  }
}

async function saveAddress() {
  await patch({ home_address: address.value.trim() })
  addressSaved.value = !error.value
}

function homeFromLast() {
  const p = geo.value?.last
  if (p) void patch({ home_lat: p.lat, home_lng: p.lng })
}
function homeFromMe() {
  if (!navigator.geolocation) { error.value = t('map.geo_denied'); return }
  busy.value = true
  navigator.geolocation.getCurrentPosition(
    (pos) => { void patch({ home_lat: pos.coords.latitude, home_lng: pos.coords.longitude }) },
    () => { busy.value = false; error.value = t('map.geo_denied') },
    { enableHighAccuracy: true, timeout: 15_000 },
  )
}

const RADII = [200, 300, 500, 1000, 2000]
const radiusLabel = (r: number) => (r >= 1000 ? t('map.radius_km', { n: r / 1000 }) : t('map.radius_m', { n: r }))

const ago = computed(() => {
  const at = geo.value?.last?.at
  if (!at) return ''
  const n = Math.round((Date.now() - new Date(at).getTime()) / 60_000)
  return n < 1 ? t('map.now') : t('map.ago', { n })
})
const googleUrl = computed(() => {
  const p = geo.value?.last
  return p ? `https://maps.google.com/?q=${p.lat.toFixed(5)},${p.lng.toFixed(5)}` : ''
})

// ---------------------------------------------------------------- Leaflet
const mapEl = ref<HTMLElement | null>(null)
let map: L.Map | null = null
let layer: L.LayerGroup | null = null
let fitted = false

function draw() {
  const g = geo.value
  if (!g?.enabled || !mapEl.value) return
  if (!map) {
    map = L.map(mapEl.value, { zoomControl: true, attributionControl: true }).setView([43.2389, 76.8897], 15)
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19, attribution: '© OpenStreetMap',
    }).addTo(map)
    layer = L.layerGroup().addTo(map)
  }
  layer!.clearLayers()
  const pts: L.LatLngExpression[] = g.track.map((p) => [p.lat, p.lng])
  if (g.home) {
    L.circle([g.home.lat, g.home.lng], { radius: g.home.radius, color: '#5b5fef', weight: 2, fillColor: '#5b5fef', fillOpacity: 0.08 }).addTo(layer!)
    L.circleMarker([g.home.lat, g.home.lng], { radius: 6, color: '#5b5fef', fillColor: '#fff', fillOpacity: 1, weight: 3 }).addTo(layer!)
  }
  if (pts.length > 1) L.polyline(pts, { color: '#5b5fef', weight: 4, opacity: 0.55, dashArray: '2 8', lineCap: 'round' }).addTo(layer!)
  if (g.last) {
    const out = g.inside === false
    L.circle([g.last.lat, g.last.lng], { radius: Math.max(g.last.accuracy, 10), stroke: false, fillColor: out ? '#ff6b5b' : '#9be15d', fillOpacity: 0.2, className: 'geo-pulse' }).addTo(layer!)
    L.circleMarker([g.last.lat, g.last.lng], { radius: 11, color: '#fff', weight: 4, fillColor: out ? '#ff6b5b' : '#2f9e44', fillOpacity: 1 })
      .bindTooltip(name.value, { permanent: true, direction: 'top', offset: [0, -12] }).addTo(layer!)
  }
  if (!fitted) {
    const all: L.LatLngExpression[] = [...pts]
    if (g.home) all.push([g.home.lat, g.home.lng])
    if (all.length) map.fitBounds(L.latLngBounds(all).pad(0.3), { maxZoom: 17 })
    fitted = true
  }
}
watch(geo, () => nextTick(draw))
onBeforeUnmount(() => { map?.remove(); map = null })
</script>

<template>
  <div class="px-5 pt-8 pb-28 lg:px-0 lg:pt-0">
    <BackHeader :title="t('map.where', { name })" fallback="/app" />

    <div v-if="!geo && !error" class="space-y-3"><Skeleton :rows="1" h="h-24" /><Skeleton :rows="1" h="h-80" /></div>

    <!-- выключено: объясняем и просим согласие -->
    <section v-else-if="geo && !geo.enabled" class="rounded-card bg-surface p-5 shadow-soft">
      <span class="icon-ring relative grid size-14 place-items-center rounded-full bg-indigo-soft text-primary"><MapPin class="size-7" /></span>
      <h2 class="mt-4 text-h2">{{ t('map.off_title', { name }) }}</h2>
      <p class="mt-2 text-body text-muted">{{ t('map.off_text') }}</p>
      <Button class="mt-5" block :loading="busy" @click="patch({ enabled: true })">{{ t('map.enable') }}</Button>
    </section>

    <template v-else-if="geo">
      <!-- статус -->
      <section class="rounded-card bg-surface p-4 shadow-soft">
        <div class="flex flex-wrap items-center gap-2">
          <span class="inline-flex min-h-8 items-center gap-1.5 rounded-full px-3 text-small font-semibold"
            :class="geo.inside === false ? 'bg-coral text-coral-ink' : geo.inside ? 'bg-lime text-lime-ink' : 'bg-surface-2 text-ink'">
            <Home class="size-4" aria-hidden="true" />
            {{ geo.inside === false ? t('map.outside') : geo.inside ? t('map.inside') : t('map.no_home') }}
          </span>
          <span v-if="geo.last" class="text-small text-muted">{{ ago }} · {{ t('map.accuracy', { m: Math.round(geo.last.accuracy) }) }}</span>
          <span v-if="geo.last?.battery != null" class="inline-flex items-center gap-1 text-small text-muted">
            <BatteryMedium class="size-4" aria-hidden="true" /> {{ t('map.battery', { n: geo.last.battery }) }}
          </span>
        </div>
        <p v-if="!geo.last" class="mt-3 text-small text-muted">{{ t('map.no_points', { name }) }}</p>
      </section>

      <div ref="mapEl" class="relative z-0 mt-4 h-[min(420px,55dvh)] overflow-hidden rounded-card bg-surface-2 shadow-soft" role="img" :aria-label="t('map.where', { name })" />

      <a v-if="googleUrl" :href="googleUrl" target="_blank" rel="noopener" class="press btn btn-soft mt-3 inline-flex min-h-12 items-center gap-2 rounded-full bg-indigo-soft px-5 text-small font-semibold text-primary">
        <ExternalLink class="size-4" /> {{ t('map.open_google') }}
      </a>

      <!-- домашняя зона -->
      <section class="mt-5 rounded-card bg-surface p-5 shadow-soft">
        <h2 class="text-h3">{{ t('map.radius') }}</h2>
        <p class="mt-1 text-small text-muted">{{ t('map.zone_hint') }}</p>
        <div class="mt-3 flex flex-wrap gap-2">
          <Chip v-for="r in RADII" :key="r" :active="geo.home?.radius === r" @click="patch({ radius: r })">{{ radiusLabel(r) }}</Chip>
        </div>
        <div class="mt-4 flex flex-wrap gap-2">
          <Button v-if="geo.last" size="sm" variant="secondary" :disabled="busy" @click="homeFromLast"><Home class="size-5" /> {{ t('map.home_here') }}</Button>
          <Button size="sm" variant="ghost" :disabled="busy" @click="homeFromMe"><LocateFixed class="size-5" /> {{ t('map.home_me') }}</Button>
        </div>
      </section>

      <!-- адрес для экрана «Не знаю, где я» -->
      <form class="mt-5 rounded-card bg-surface p-5 shadow-soft" @submit.prevent="saveAddress">
        <label for="home-address" class="text-h3">{{ t('map.address') }}</label>
        <p class="mt-1 text-small text-muted">{{ t('map.address_hint', { name }) }}</p>
        <input id="home-address" v-model="address" maxlength="200" :placeholder="t('map.address_ph')" autocomplete="street-address"
          class="mt-3 h-14 w-full rounded-full border-[1.5px] border-transparent bg-surface-2 px-5 text-ink placeholder:text-muted field-focus focus:outline-none focus-visible:border-indigo"
          @input="addressSaved = false" />
        <div class="mt-3 flex items-center gap-3">
          <Button size="sm" type="submit" :disabled="busy || address.trim() === (geo.home_address ?? '')">{{ t('common.save') }}</Button>
          <span v-if="addressSaved" class="text-small font-semibold text-lime-ink" role="status">{{ t('map.address_saved') }}</span>
        </div>
      </form>

      <Button class="mt-5" variant="ghost" block :disabled="busy" @click="patch({ enabled: false })">{{ t('map.disable') }}</Button>
    </template>
    <ErrorText :text="error" />
  </div>
</template>
