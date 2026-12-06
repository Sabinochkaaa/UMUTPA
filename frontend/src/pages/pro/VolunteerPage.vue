<script setup lang="ts">
// Волонтёр: статус проверки, прогресс к сертификату, мои семьи (после согласия), просьбы о помощи.
import { computed, onMounted, reactive, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ArrowRight, Award, CheckCircle2, Clock, HandHeart, MapPin, Phone } from 'lucide-vue-next'
import { careApi, pro, errorCode, type HelpRequest, type Progress, type VolunteerLink } from '../../api/pro'
import { useProSession } from '../../stores/pro'
import { haptic } from '../../composables/useTelegram'
import Button from '../../components/ui/Button.vue'
import ErrorText from '../../components/ui/ErrorText.vue'
import { card, d, field, pill } from '../../components/pro/ui'

const { t, te } = useI18n()
const s = useProSession()
const verified = computed(() => s.me?.status === 'active')
const requests = ref<HelpRequest[] | null>(null)
const links = ref<VolunteerLink[] | null>(null)
const progress = ref<Progress | null>(null)
const error = ref<string | null>(null)
async function load() {
  error.value = null
  try {
    ;[requests.value, links.value, progress.value] = await Promise.all([pro.helpRequests(), pro.links(), pro.progress()])
  } catch {
    error.value = t('more.load_error')
  }
}
onMounted(load)
// место в публичном рейтинге (ошибка не мешает кабинету)
const myRank = ref<number | null>(null)
onMounted(async () => {
  try { myRank.value = (await careApi.rating()).rows.find((r) => r.volunteer_id === s.me?.id)?.rank ?? null } catch { myRank.value = null }
})
const active = computed(() => (links.value ?? []).filter((x) => x.status === 'active'))
const waiting = computed(() => (links.value ?? []).filter((x) => x.status === 'requested'))
const percent = computed(() => (progress.value ? Math.min(100, Math.round((progress.value.confirmed_days / progress.value.goal) * 100)) : 0))
const rel = (r: string) => (te(`relation.${r}`) ? t(`relation.${r}`) : r)

const offerFor = ref<number | null>(null)
const message = ref('')
const busy = ref(false)
async function offer(id: number) {
  busy.value = true
  try {
    await pro.offer(id, message.value.trim())
    offerFor.value = null
    message.value = ''
    haptic.success()
    await load()
  } catch (e) {
    error.value = errorCode(e) === 'volunteer_not_verified' ? t('pro.not_verified') : errorCode(e) === 'already_offered' ? t('pro.already_offered') : t('error.save')
  } finally { busy.value = false }
}
const notes = reactive<Record<number, string>>({})
async function visit(linkId: number) {
  busy.value = true
  try {
    await pro.visit(linkId, (notes[linkId] ?? '').trim())
    notes[linkId] = ''
    haptic.success()
    await load()
  } catch (e) {
    error.value = errorCode(e) === 'visit_exists' ? t('pro.visit_exists') : t('error.save')
  } finally { busy.value = false }
}
const today = () => new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Almaty' })
const doneToday = (l: VolunteerLink) => l.visits.some((v) => v.day === today())
async function issue() {
  busy.value = true
  try { await pro.issueCertificate(); haptic.success(); await load() } catch { error.value = t('error.save') } finally { busy.value = false }
}
</script>

<template>
  <div class="space-y-6">
    <header>
      <h1 class="text-h1">{{ t('pro.vol_title', { name: s.me?.name.split(' ')[0] ?? '' }) }}</h1>
      <p class="mt-1 text-small text-muted">{{ s.me?.clinic_name }}{{ s.me?.district ? ` · ${s.me.district}` : '' }}</p>
    </header>
    <div v-if="!verified" class="mx-rise flex gap-3 rounded-card bg-amber p-5 text-amber-ink">
      <Clock class="size-6 shrink-0" aria-hidden="true" />
      <div><p class="font-semibold">{{ t('pro.wait_verify') }}</p><p class="mt-1 text-small">{{ t('pro.wait_verify_sub') }}</p></div>
    </div>
    <ErrorText :text="error" />

    <!-- прогресс -->
    <section :class="card">
      <div class="flex flex-wrap items-center gap-4">
        <p class="tabular shrink-0 text-[2.75rem] leading-none font-medium" :aria-label="progress ? t('pro.days_of', { n: progress.confirmed_days, goal: progress.goal }) : undefined">{{ progress?.confirmed_days ?? '—' }}<span class="text-faint">/{{ progress?.goal ?? 30 }}</span></p>
        <div class="min-w-0 flex-1 basis-52">
          <h2 class="text-h3">{{ t('pro.cert_progress') }}</h2>
          <p class="text-small text-muted">{{ progress ? t('pro.days_of', { n: progress.confirmed_days, goal: progress.goal }) : '…' }}<span v-if="progress?.pending_days"> · {{ t('pro.days_pending', { n: progress.pending_days }) }}</span></p>
        </div>
        <Button v-if="progress?.can_issue" variant="lime" :loading="busy" @click="issue">{{ t('pro.get_cert') }}</Button>
      </div>
      <div class="mt-4 h-3 overflow-hidden rounded-full bg-surface-2" role="progressbar" :aria-valuenow="percent" aria-valuemin="0" aria-valuemax="100">
        <div class="bar-grow-x h-full rounded-full bg-lime-ink transition-[width] duration-500 ease-soft [--d:200ms]" :style="{ width: `${percent}%` }" />
      </div>
      <p class="mt-2 text-caption text-muted">{{ t('pro.cert_rule') }}</p>
      <ul v-if="progress?.certificates.length" class="mt-4 space-y-2">
        <li v-for="c in progress.certificates" :key="c.code">
          <RouterLink :to="`/cert/${c.code}`" class="press flex items-center gap-3 rounded-2xl bg-canvas p-3 transition-colors hover:bg-surface-2">
            <Award class="size-5 text-lime-ink" aria-hidden="true" />
            <span class="flex-1 text-small font-semibold">{{ t('pro.cert_line', { days: c.days, from: d(c.period_start), to: d(c.period_end) }) }}</span>
            <span class="text-small font-semibold text-primary">{{ t('pro.open') }}</span>
          </RouterLink>
        </li>
      </ul>
    </section>

    <RouterLink to="/rating" class="press card-link group flex items-center gap-5 rounded-card border border-line bg-surface p-5">
      <span v-if="myRank" class="tabular shrink-0 text-[2.75rem] leading-none font-medium">№{{ myRank }}</span>
      <span class="min-w-0 flex-1">
        <span class="block font-semibold">{{ myRank ? t('rating.my_rank', { n: myRank }) : t('rating.link') }}</span>
        <span class="block text-small text-muted">{{ t('rating.open') }}</span>
      </span>
      <ArrowRight class="chev-nudge size-5 shrink-0 text-muted" aria-hidden="true" />
    </RouterLink>

    <!-- мои семьи -->
    <section v-if="active.length || waiting.length" class="stagger space-y-3">
      <h2 class="text-h2">{{ t('pro.my_families') }}</h2>
      <article v-for="l in active" :key="l.id" :class="card">
        <div class="flex flex-wrap items-start gap-3">
          <span class="grid size-12 shrink-0 place-items-center rounded-2xl bg-indigo-soft text-h2 font-bold text-primary">{{ l.elder?.elder_name.charAt(0) }}</span>
          <div class="min-w-0 flex-1 basis-52">
            <p class="text-h3">{{ l.elder?.elder_name }}</p>
            <p v-if="l.elder?.home_address" class="mt-1 flex items-center gap-1 text-small text-muted"><MapPin class="size-4 shrink-0" aria-hidden="true" /> {{ l.elder.home_address }}</p>
            <p class="mt-1 text-caption text-muted">{{ t('pro.visits_n', { n: l.visits.filter((v) => v.counted).length }) }}</p>
          </div>
        </div>
        <ul class="mt-3 flex flex-wrap gap-2">
          <li v-for="r in l.elder?.relatives ?? []" :key="r.id">
            <a v-if="r.phone" :href="`tel:${r.phone}`" class="press inline-flex h-10 items-center gap-2 rounded-full bg-canvas px-4 text-small font-semibold"><Phone class="size-4 text-primary" aria-hidden="true" /> {{ r.name }} · {{ rel(r.relation) }}</a>
            <span v-else class="inline-flex h-10 items-center rounded-full bg-canvas px-4 text-small text-muted">{{ r.name }} · {{ rel(r.relation) }}</span>
          </li>
        </ul>
        <div v-if="l.elder?.today.length" class="mt-3 rounded-2xl bg-canvas p-3">
          <p class="mb-1 text-caption font-semibold text-muted">{{ t('pro.today_plan') }}</p>
          <p v-for="i in l.elder.today" :key="`${i.time}${i.title}`" class="text-small tabular"><b>{{ i.time }}</b> {{ i.title }} <span class="text-muted">· {{ t(`status.${i.status}`) }}</span></p>
        </div>
        <div class="mt-4 flex flex-wrap items-center gap-2">
          <template v-if="!doneToday(l)">
            <input v-model="notes[l.id]" :class="field" class="min-w-48 flex-1" :placeholder="t('pro.visit_note_ph')" maxlength="300" :aria-label="t('pro.visit_note_ph')" />
            <Button variant="lime" :loading="busy" @click="visit(l.id)"><HandHeart class="size-4" aria-hidden="true" /> {{ t('pro.helped_today') }}</Button>
          </template>
          <p v-else class="flex items-center gap-2 text-small font-semibold text-lime-ink"><CheckCircle2 class="size-5" aria-hidden="true" /> {{ t('pro.helped_done') }}</p>
        </div>
      </article>
      <article v-for="l in waiting" :key="l.id" :class="card" class="flex items-center gap-3">
        <Clock class="size-5 shrink-0 text-amber-ink" aria-hidden="true" />
        <p class="flex-1 text-small">{{ t('pro.waiting_family', { district: l.request?.district ?? '' }) }}</p>
      </article>
    </section>

    <!-- просьбы -->
    <section class="space-y-3">
      <h2 class="text-h2">{{ t('pro.requests') }}</h2>
      <p class="text-small text-muted">{{ t('pro.requests_sub') }}</p>
      <div v-if="!requests" class="space-y-2"><div v-for="i in 3" :key="i" class="skeleton h-24 rounded-card" aria-hidden="true" /></div>
      <p v-else-if="!requests.length" :class="card" class="text-small text-muted">{{ t('pro.no_requests') }}</p>
      <article v-for="r in requests ?? []" :key="r.id" :class="card">
        <div class="flex flex-wrap items-start gap-3">
          <MapPin class="mt-0.5 size-5 shrink-0 text-primary" aria-hidden="true" />
          <div class="min-w-0 flex-1 basis-52">
            <p class="font-semibold">{{ r.district }}</p>
            <div class="mt-2 flex flex-wrap gap-1.5"><span v-for="k in r.kinds" :key="k" :class="[pill, 'bg-indigo-soft text-primary']">{{ t(`help.${k}`) }}</span></div>
            <p v-if="r.note" class="mt-2 text-small text-muted">«{{ r.note }}»</p>
          </div>
          <span v-if="r.offered" :class="[pill, 'bg-lime text-lime-ink']">{{ t('pro.offered') }}</span>
          <Button v-else-if="offerFor !== r.id" size="sm" :disabled="!verified" @click="offerFor = r.id">{{ t('pro.offer') }}</Button>
        </div>
        <form v-if="offerFor === r.id" class="mt-3 flex flex-wrap gap-2" @submit.prevent="offer(r.id)">
          <input v-model="message" :class="field" class="min-w-48 flex-1" :placeholder="t('pro.offer_ph')" maxlength="300" :aria-label="t('pro.offer_ph')" />
          <Button type="submit" size="sm" :loading="busy">{{ t('pro.send') }}</Button>
        </form>
      </article>
    </section>
  </div>
</template>
