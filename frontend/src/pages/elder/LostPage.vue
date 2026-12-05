<script setup lang="ts">
// «Не знаю, где я»: семья сразу получает тревогу с точкой на карте,
// а экран становится запиской для прохожего: имя, просьба о помощи, адрес дома, телефоны родных
// и маршрут домой. Текст для прохожего — на языке близкого и на втором языке страны.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Home, MapPinned, Phone } from 'lucide-vue-next'
import { api, ApiError } from '../../api'
import type { Lang, LostResult } from '../../api/types'
import { i18n } from '../../i18n'
import { useAudioUnlock } from '../../composables/useAudioUnlock'
import { useElder } from '../../composables/elder/useElder'
import { useElderShell } from '../../composables/elder/useElderShell'
import ElderLayout from '../../components/elder/ElderLayout.vue'
import ElderButton from '../../components/elder/ElderButton.vue'

const route = useRoute()
const router = useRouter()
const elder = useElder()
const { t, lang, speechLang } = elder
const audio = useAudioUnlock()

useElderShell()
elder.setToken(String(route.params.token))

const res = ref<LostResult | null>(null)
const failed = ref(false)

// точка — только если семья включила карту; ждём не дольше 8 секунд, тревога важнее точности
function here(): Promise<GeolocationCoordinates | null> {
  if (!elder.poll.value?.geo || !navigator.geolocation) return Promise.resolve(null)
  return new Promise((ok) => {
    navigator.geolocation.getCurrentPosition((p) => ok(p.coords), () => ok(null),
      { enableHighAccuracy: true, timeout: 8_000, maximumAge: 60_000 })
  })
}

async function send() {
  failed.value = false
  try {
    if (!elder.poll.value) await elder.refresh()
    const c = await here()
    res.value = await api.elderLost(elder.token.value, c ? { lat: c.latitude, lng: c.longitude, accuracy: Math.round(c.accuracy || 0) } : {})
    void audio.play({ url: null, text: `${t('elder.lost_title')}. ${status.value}`, lang: speechLang.value, chime: false })
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) elder.badToken.value = true
    failed.value = true
  }
}
onMounted(send)
onBeforeUnmount(() => audio.stop())

const status = computed(() => {
  if (failed.value) return t('elder.no_internet')
  if (!res.value) return t('elder.lost_sending')
  return res.value.notified ? t('elder.lost_sent') : t('elder.lost_nobody')
})

// второй язык записки: казахский ↔ русский; турецкий и английский — плюс русский
const other = computed<Lang>(() => (lang.value === 'ru' ? 'kk' : 'ru'))
const tp = (key: string, l: Lang, params: Record<string, unknown> = {}) => i18n.global.t(key, params, { locale: l })

const name = computed(() => res.value?.elder_name ?? elder.poll.value?.elder_name ?? '')
const calls = computed(() => {
  if (res.value?.calls.length) return res.value.calls
  const c = elder.poll.value?.call
  return c ? [{ name: c.name, relation: '', phone: c.phone }] : []
})
const routeUrl = computed(() => {
  const h = res.value?.home
  return h ? `https://www.google.com/maps/dir/?api=1&destination=${h.lat.toFixed(6)},${h.lng.toFixed(6)}&travelmode=walking` : ''
})
const home = () => router.replace(`/e/${elder.token.value}`)
</script>

<template>
  <div v-if="elder.badToken.value" class="flex min-h-dvh items-center bg-elder">
    <div class="mx-auto w-full max-w-[480px] px-6 py-12 text-ink">
      <p lang="kk" class="text-elder-phrase font-semibold">Сілтеме жұмыс істемейді. Туыстарыңыздан жаңасын сұраңыз.</p>
      <p lang="ru" class="mt-6 text-elder-body text-muted">Ссылка не работает. Попросите родственника прислать новую.</p>
    </div>
  </div>

  <ElderLayout v-else>
    <template #hero>
      <h1 class="text-elder-title font-bold tracking-[-0.02em]">{{ t('elder.lost_title') }}</h1>
      <p class="mt-2 text-elder-body text-white/90" role="status">{{ status }}</p>
    </template>

    <!-- записка для прохожего -->
    <section class="mx-rise rounded-card bg-surface p-5 shadow-soft" :lang="lang">
      <p class="text-elder-title font-bold leading-tight tracking-[-0.02em]">{{ tp('lost.p_hello', lang, { name }) }}</p>
      <p class="mt-3 text-elder-phrase">{{ tp('lost.p_help', lang) }}</p>
      <template v-if="res?.home_address">
        <p class="mt-4 text-elder-body text-muted">{{ tp('lost.p_addr', lang) }}</p>
        <p class="text-elder-phrase font-bold">{{ res.home_address }}</p>
      </template>
      <template v-if="calls.length">
        <p class="mt-4 text-elder-body text-muted">{{ tp('lost.p_call', lang) }}</p>
        <p v-for="c in calls" :key="c.phone" class="text-elder-phrase font-bold tabular">{{ c.name }} · {{ c.phone }}</p>
      </template>
    </section>

    <section class="mx-rise mt-4 rounded-card bg-surface-2 p-4 [--d:90ms]" :lang="other">
      <p class="text-elder-body font-bold">{{ tp('lost.p_hello', other, { name }) }}</p>
      <p class="mt-1 text-elder-body">{{ tp('lost.p_help', other) }}</p>
    </section>

    <template #actions>
      <ElderButton v-if="calls[0]" variant="ink" :icon="Phone" :href="`tel:${calls[0].phone}`">{{ t('elder.lost_call', { name: calls[0].name }) }}</ElderButton>
      <ElderButton v-if="routeUrl" :icon="MapPinned" :href="routeUrl">{{ t('elder.lost_route') }}</ElderButton>
      <ElderButton v-if="failed" variant="white" @click="send">{{ t('elder.lost') }}</ElderButton>
      <ElderButton :icon="Home" @click="home">{{ t('elder.home') }}</ElderButton>
    </template>
  </ElderLayout>
</template>
