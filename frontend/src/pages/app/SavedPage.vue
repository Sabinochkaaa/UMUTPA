<script setup lang="ts">
// Расписание сохранено (/app/drafts/:id/saved?first=<iso>): экран успеха по референсу BIORG.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import { useSession } from '../../stores/session'
import { useFormat } from '../../composables/useFormat'
import { useMainButton } from '../../composables/useTelegram'
import { addDays, localParts } from '../../lib/time'
import SuccessScreen from '../../components/ui/SuccessScreen.vue'
import Button from '../../components/ui/Button.vue'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const session = useSession()
const f = useFormat()

const text = computed(() => {
  const first = typeof route.query.first === 'string' ? route.query.first : null
  const tz = session.family?.tz
  if (!first || !tz || Number.isNaN(Date.parse(first))) return undefined
  const day = localParts(new Date(first), tz).date
  const today = localParts(new Date(), tz).date
  const when = day === today ? t('saved.today') : day === addDays(today, 1) ? t('saved.tomorrow') : f.dateShort(day)
  return t('saved.first', { when, time: f.hmm(first, tz) })
})

const home = () => router.replace('/app')
const tgMain = useMainButton({ text: computed(() => t('action.go_home')), onClick: home })
</script>

<template>
  <div class="mx-auto max-w-2xl px-5 pt-6 lg:mx-0 lg:max-w-none lg:px-0 lg:pt-0">
    <SuccessScreen :title="t('saved.title')" :text="text">
      <Button v-if="!tgMain" block variant="primary" @click="home">{{ t('action.go_home') }}</Button>
      <Button block variant="secondary" @click="router.replace('/app/add')">{{ t('action.add_more') }}</Button>
    </SuccessScreen>
  </div>
</template>
