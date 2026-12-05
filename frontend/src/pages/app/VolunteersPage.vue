<script setup lang="ts">
// «Волонтёры»: семья просит помощи (видят только район и вид помощи), соглашается на конкретного проверенного
// волонтёра и подтверждает его визиты. За 30 дней волонтёр получает сертификат.
import { onMounted, reactive, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { BadgeCheck, Check, HandHeart, Phone, ShieldCheck, Trophy, X } from 'lucide-vue-next'
import { careApi, type FamilyLink, type HelpKind, type HelpRequest } from '../../api/pro'
import { confirmDialog, haptic } from '../../composables/useTelegram'
import BackHeader from '../../components/people/BackHeader.vue'
import Button from '../../components/ui/Button.vue'
import Chip from '../../components/ui/Chip.vue'
import ErrorText from '../../components/ui/ErrorText.vue'
import Skeleton from '../../components/ui/Skeleton.vue'
import { card, d, field, label, pill } from '../../components/pro/ui'

const { t } = useI18n()
const data = ref<{ requests: HelpRequest[]; links: FamilyLink[] } | null>(null)
const error = ref<string | null>(null)
async function load() {
  error.value = null
  try { data.value = await careApi.volunteers() } catch { error.value = t('more.load_error') }
}
onMounted(load)

const KINDS: HelpKind[] = ['walk', 'company', 'shopping', 'meds', 'call', 'home']
const form = reactive({ district: '', kinds: [] as HelpKind[], note: '' })
const open = ref(false)
const saving = ref(false)
const toggleKind = (k: HelpKind) => (form.kinds = form.kinds.includes(k) ? form.kinds.filter((x) => x !== k) : [...form.kinds, k])
async function create() {
  error.value = null
  if (!form.district.trim() || !form.kinds.length) { error.value = t('pro.fill_all'); return }
  saving.value = true
  try {
    await careApi.createRequest({ district: form.district.trim(), kinds: form.kinds, note: form.note.trim() })
    Object.assign(form, { district: '', kinds: [], note: '' })
    open.value = false
    haptic.success()
    await load()
  } catch { error.value = t('error.save') } finally { saving.value = false }
}
async function close(r: HelpRequest) {
  await careApi.patchRequest(r.id, { status: r.status === 'closed' ? 'open' : 'closed' })
  await load()
}
async function act(l: FamilyLink, action: 'accept' | 'decline' | 'end') {
  if (action === 'end' && !(await confirmDialog(t('vol.end_confirm', { name: l.volunteer.name })))) return
  data.value = await careApi.linkAction(l.id, action)
  haptic.success()
}
async function review(id: number, action: 'confirm' | 'reject') {
  await careApi.reviewVisit(id, action)
  await load()
}
</script>

<template>
  <div class="px-4 pt-4 lg:px-0 lg:pt-0">
    <BackHeader :title="t('vol.title')" fallback="/app" />
    <div class="mb-5 flex gap-3 rounded-card bg-indigo-soft p-4 text-small">
      <ShieldCheck class="size-5 shrink-0 text-primary" aria-hidden="true" />
      <p>{{ t('vol.safety') }}</p>
    </div>
    <RouterLink to="/rating" class="press mb-5 flex items-center gap-3 rounded-card bg-surface p-4 font-semibold hover:bg-surface-2">
      <Trophy class="size-5 shrink-0 text-lime-ink" aria-hidden="true" />
      <span class="flex-1">{{ t('rating.link') }}</span>
      <span class="text-small text-primary">{{ t('rating.open') }}</span>
    </RouterLink>
    <ErrorText :text="error" />
    <div v-if="!data" class="space-y-3"><Skeleton v-for="i in 3" :key="i" class="h-24 rounded-card" /></div>
    <div v-else class="space-y-5">
      <!-- предложения и активные волонтёры -->
      <section v-for="l in data.links.filter((x) => x.status === 'requested' || x.status === 'active')" :key="l.id" :class="card">
        <div class="flex flex-wrap items-start gap-3">
          <span class="grid size-12 shrink-0 place-items-center rounded-2xl bg-lime text-h2 font-bold text-lime-ink">{{ l.volunteer.name.charAt(0) }}</span>
          <div class="min-w-0 flex-1 basis-52">
            <p class="font-semibold">{{ l.volunteer.name }} <BadgeCheck v-if="l.volunteer.verified" class="inline size-4 text-primary" :aria-label="t('vol.verified')" /></p>
            <p class="text-caption text-muted">{{ [l.volunteer.district, l.volunteer.clinic_name ? t('vol.checked_by', { clinic: l.volunteer.clinic_name }) : null].filter(Boolean).join(' · ') }}</p>
            <p v-if="l.volunteer.about" class="mt-1 text-small text-muted">{{ l.volunteer.about }}</p>
            <p v-if="l.message" class="mt-2 rounded-2xl bg-canvas p-3 text-small">«{{ l.message }}»</p>
          </div>
          <span :class="[pill, l.status === 'active' ? 'bg-lime text-lime-ink' : 'bg-amber text-amber-ink']">{{ t(`vol.status.${l.status}`) }}</span>
        </div>
        <div v-if="l.status === 'requested'" class="mt-4 flex flex-wrap gap-2">
          <Button size="sm" variant="lime" @click="act(l, 'accept')"><Check class="size-4" aria-hidden="true" /> {{ t('vol.accept') }}</Button>
          <Button size="sm" variant="ghost" @click="act(l, 'decline')"><X class="size-4" aria-hidden="true" /> {{ t('vol.decline') }}</Button>
          <p class="w-full text-caption text-muted">{{ t('vol.accept_hint') }}</p>
        </div>
        <template v-else>
          <div class="mt-3 flex flex-wrap items-center gap-2">
            <a v-if="l.volunteer.phone" :href="`tel:${l.volunteer.phone}`" class="press inline-flex h-10 items-center gap-2 rounded-full bg-indigo-soft px-4 text-small font-semibold text-primary"><Phone class="size-4" aria-hidden="true" /> {{ l.volunteer.phone }}</a>
            <span class="text-caption text-muted">{{ t('vol.days', { n: l.volunteer.confirmed_days }) }}</span>
            <button type="button" class="ml-auto text-small font-semibold text-coral-ink hover:underline" @click="act(l, 'end')">{{ t('vol.end') }}</button>
          </div>
          <ul v-if="l.visits.some((v) => v.status === 'pending')" class="mt-3 space-y-2">
            <li v-for="v in l.visits.filter((x) => x.status === 'pending')" :key="v.id" class="flex flex-wrap items-center gap-2 rounded-2xl bg-amber/60 p-3">
              <span class="min-w-0 flex-1 text-small"><b>{{ d(v.day) }}</b> {{ v.note ? `· ${v.note}` : '' }}</span>
              <Button size="sm" variant="white" @click="review(v.id, 'confirm')">{{ t('vol.confirm_visit') }}</Button>
              <button type="button" class="text-small font-semibold text-coral-ink" @click="review(v.id, 'reject')">{{ t('vol.reject_visit') }}</button>
            </li>
          </ul>
        </template>
      </section>

      <!-- просьбы -->
      <section :class="card">
        <div class="mb-3 flex items-center justify-between gap-2">
          <h2 class="flex items-center gap-2 text-h3"><HandHeart class="size-5 text-primary" aria-hidden="true" /> {{ t('vol.requests') }}</h2>
          <Button size="sm" variant="secondary" @click="open = !open">{{ t('vol.ask') }}</Button>
        </div>
        <form v-if="open" class="mb-4 space-y-3 rounded-2xl bg-canvas p-4" @submit.prevent="create">
          <div><label :class="label" for="h-district">{{ t('pro.district') }}</label><input id="h-district" v-model="form.district" :class="field" :placeholder="t('pro.district_ph')" maxlength="80" /></div>
          <div>
            <span :class="label">{{ t('vol.what_help') }}</span>
            <div class="flex flex-wrap gap-2"><Chip v-for="k in KINDS" :key="k" :active="form.kinds.includes(k)" @click="toggleKind(k)">{{ t(`help.${k}`) }}</Chip></div>
          </div>
          <div><label :class="label" for="h-note">{{ t('vol.note') }}</label><input id="h-note" v-model="form.note" :class="field" :placeholder="t('vol.note_ph')" maxlength="200" /></div>
          <p class="text-caption text-muted">{{ t('vol.note_hint') }}</p>
          <Button type="submit" size="sm" :loading="saving">{{ t('vol.publish') }}</Button>
        </form>
        <p v-if="!data.requests.length" class="text-small text-muted">{{ t('vol.no_requests') }}</p>
        <ul v-else class="space-y-2">
          <li v-for="r in data.requests" :key="r.id" class="flex flex-wrap items-center gap-2 rounded-2xl bg-canvas p-3">
            <div class="min-w-0 flex-1 basis-52">
              <p class="text-small font-semibold">{{ r.district }} · {{ r.kinds.map((k) => t(`help.${k}`)).join(', ') }}</p>
              <p v-if="r.note" class="text-caption text-muted">{{ r.note }}</p>
            </div>
            <span :class="[pill, r.status === 'open' ? 'bg-indigo-soft text-primary' : r.status === 'matched' ? 'bg-lime text-lime-ink' : 'bg-surface-2 text-muted']">{{ t(`vol.req.${r.status}`) }}</span>
            <button v-if="r.status !== 'matched'" type="button" class="text-small font-semibold text-muted hover:text-ink" @click="close(r)">{{ r.status === 'closed' ? t('vol.reopen') : t('vol.close') }}</button>
          </li>
        </ul>
      </section>
    </div>
  </div>
</template>
