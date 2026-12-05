<script setup lang="ts">
// Пациенты поликлиники: список, новый пациент (семья создаётся сразу, код — родным), прикрепить по коду семьи,
// записи на ближайшую неделю.
import { computed, onMounted, reactive, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { CalendarClock, Link2, Search, UserPlus } from 'lucide-vue-next'
import { pro, errorCode, type Appointment, type Clinic, type PatientBrief, type Staff } from '../../api/pro'
import type { Lang } from '../../api/types'
import { useProSession } from '../../stores/pro'
import { copyText } from '../../components/people/share'
import Button from '../../components/ui/Button.vue'
import Chip from '../../components/ui/Chip.vue'
import ErrorText from '../../components/ui/ErrorText.vue'
import { age, card, dt, field, label, pill } from '../../components/pro/ui'

const { t } = useI18n()
const router = useRouter()
const s = useProSession()
const isAdmin = computed(() => s.me?.role === 'admin')
const isDoctor = computed(() => s.me?.role === 'doctor')

const list = ref<PatientBrief[] | null>(null)
const agenda = ref<Appointment[]>([])
const doctors = ref<Staff[]>([])
const clinics = ref<Clinic[]>([])
const mine = ref(false)
const query = ref('')
const loadError = ref<string | null>(null)

async function load() {
  loadError.value = null
  try {
    const [p, a] = await Promise.all([pro.patients({ mine: mine.value || undefined }), pro.agenda(7)])
    list.value = p
    agenda.value = a.filter((x) => x.status === 'planned')
    if (!isDoctor.value) {
      ;[doctors.value, clinics.value] = await Promise.all([pro.staff({ role: 'doctor', status: 'active' }), pro.clinics()])
    }
  } catch {
    loadError.value = t('more.load_error')
  }
}
onMounted(load)
const shown = computed(() => {
  const q = query.value.trim().toLowerCase()
  return (list.value ?? []).filter((x) => !q || x.elder_name.toLowerCase().includes(q) || x.diagnosis.toLowerCase().includes(q))
})

// новый пациент
type Mode = null | 'new' | 'attach'
const mode = ref<Mode>(null)
const form = reactive({
  elder_name: '', birth_year: '' as string | number, diagnosis: '', language: 'kk' as Lang, relative_name: '', relation: 'daughter',
  relative_phone: '', doctor_id: null as number | null, clinic_id: null as number | null, consent: false,
})
const code = ref('')
const saving = ref(false)
const error = ref<string | null>(null)
const created = ref<{ name: string; code: string; id: number } | null>(null)

async function createPatient() {
  error.value = null
  if (!form.elder_name.trim() || !form.relative_name.trim()) { error.value = t('pro.fill_all'); return }
  if (!form.consent) { error.value = t('pro.consent_needed'); return }
  saving.value = true
  try {
    const r = await pro.createPatient({
      elder_name: form.elder_name.trim(), language: form.language, tz: 'Asia/Almaty',
      birth_year: form.birth_year ? Number(form.birth_year) : null, diagnosis: form.diagnosis,
      relative_name: form.relative_name.trim(), relation: form.relation, relative_phone: form.relative_phone || null,
      doctor_id: isDoctor.value ? undefined : form.doctor_id, clinic_id: isAdmin.value ? form.clinic_id : undefined, consent: true,
    })
    created.value = { name: r.patient.elder_name, code: r.family_code, id: r.patient.family_id }
    Object.assign(form, { elder_name: '', birth_year: '', diagnosis: '', relative_name: '', relative_phone: '', consent: false })
    mode.value = null
    await load()
  } catch (e) {
    const c = errorCode(e)
    error.value = c === 'clinic_required' ? t('pro.clinic_required') : c === 'validation_error' ? t('pro.check_fields') : t('error.save')
  } finally {
    saving.value = false
  }
}
async function attach() {
  error.value = null
  if (code.value.trim().length < 6) { error.value = t('pro.code_6'); return }
  saving.value = true
  try {
    const r = await pro.attachPatient(code.value.trim().toUpperCase(), isAdmin.value ? form.clinic_id : undefined)
    router.push(`/pro/patients/${r.patient.family_id}`)
  } catch (e) {
    const c = errorCode(e)
    error.value = c === 'code_not_found' ? t('login.bad_code') : c === 'already_attached' ? t('pro.already_attached') : t('error.save')
  } finally {
    saving.value = false
  }
}
const invite = (c: string) => t('pro.invite_text', { code: c, url: `${location.origin}/login?code=${c}` })
const copied = ref(false)
async function copyInvite() { if (created.value) { await copyText(invite(created.value.code)); copied.value = true } }
const statusTone = (st: string) => (st === 'online' ? 'bg-lime text-lime-ink' : st === 'offline' ? 'bg-coral text-coral-ink' : 'bg-surface-2 text-muted')
</script>

<template>
  <div class="space-y-6">
    <header class="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 class="text-h1">{{ t('pro.patients_title') }}</h1>
        <p class="mt-1 text-small text-muted">{{ s.me?.clinic_name ?? t('pro.all_clinics') }}</p>
      </div>
      <div class="flex gap-2">
        <Button size="sm" variant="secondary" @click="mode = mode === 'attach' ? null : 'attach'"><Link2 class="size-4" aria-hidden="true" /> {{ t('pro.attach') }}</Button>
        <Button size="sm" @click="mode = mode === 'new' ? null : 'new'"><UserPlus class="size-4" aria-hidden="true" /> {{ t('pro.new_patient') }}</Button>
      </div>
    </header>
    <ErrorText :text="loadError" />

    <div v-if="created" class="mx-pop rounded-card bg-lime p-5">
      <p class="font-semibold">{{ t('pro.patient_created', { name: created.name }) }}</p>
      <p class="mt-2 text-small">{{ t('pro.give_code') }}</p>
      <p class="mt-2 font-mono text-h1 tracking-[0.2em]">{{ created.code }}</p>
      <div class="mt-3 flex flex-wrap gap-2">
        <Button size="sm" variant="white" @click="copyInvite">{{ copied ? t('common.copied') : t('pro.copy_invite') }}</Button>
        <Button size="sm" variant="ghost" @click="router.push(`/pro/patients/${created.id}`)">{{ t('pro.open_card') }}</Button>
      </div>
    </div>

    <form v-if="mode === 'new'" :class="card" class="mx-rise grid gap-3 sm:grid-cols-2" @submit.prevent="createPatient">
      <h2 class="text-h3 sm:col-span-2">{{ t('pro.new_patient') }}</h2>
      <div><label :class="label" for="p-name">{{ t('pro.patient_name') }}</label><input id="p-name" v-model="form.elder_name" :class="field" maxlength="80" /></div>
      <div><label :class="label" for="p-year">{{ t('pro.birth_year') }}</label><input id="p-year" v-model="form.birth_year" :class="field" type="number" min="1900" max="2100" placeholder="1946" /></div>
      <div class="sm:col-span-2"><label :class="label" for="p-dx">{{ t('pro.diagnosis') }}</label><input id="p-dx" v-model="form.diagnosis" :class="field" :placeholder="t('pro.diagnosis_ph')" maxlength="500" /></div>
      <div>
        <label :class="label" for="p-lang">{{ t('pro.patient_lang') }}</label>
        <select id="p-lang" v-model="form.language" :class="field"><option value="kk">Қазақша</option><option value="ru">Русский</option><option value="tr">Türkçe</option><option value="en">English</option></select>
      </div>
      <div v-if="!isDoctor && doctors.length">
        <label :class="label" for="p-doc">{{ t('pro.attending') }}</label>
        <select id="p-doc" v-model="form.doctor_id" :class="field">
          <option :value="null">—</option>
          <option v-for="x in doctors.filter((x) => !isAdmin || !form.clinic_id || x.clinic_id === form.clinic_id)" :key="x.id" :value="x.id">{{ x.name }} · {{ x.specialty }}</option>
        </select>
      </div>
      <div v-if="isAdmin">
        <label :class="label" for="p-clinic">{{ t('pro.clinic') }}</label>
        <select id="p-clinic" v-model.number="form.clinic_id" :class="field"><option :value="null" disabled>{{ t('pro.choose') }}</option><option v-for="c in clinics" :key="c.id" :value="c.id">{{ c.name }}</option></select>
      </div>
      <div><label :class="label" for="p-rel">{{ t('pro.relative_name') }}</label><input id="p-rel" v-model="form.relative_name" :class="field" maxlength="60" /></div>
      <div>
        <label :class="label" for="p-relation">{{ t('pro.relation') }}</label>
        <select id="p-relation" v-model="form.relation" :class="field">
          <option v-for="r in ['daughter', 'son', 'spouse', 'grandchild', 'other']" :key="r" :value="r">{{ t(`relation.${r}`) }}</option>
        </select>
      </div>
      <div><label :class="label" for="p-phone">{{ t('pro.relative_phone') }}</label><input id="p-phone" v-model="form.relative_phone" :class="field" type="tel" maxlength="20" /></div>
      <label class="flex items-start gap-3 text-small sm:col-span-2">
        <input v-model="form.consent" type="checkbox" class="mt-1 size-5 accent-[var(--color-primary)]" />
        <span>{{ t('pro.consent_text') }}</span>
      </label>
      <div class="sm:col-span-2"><ErrorText :text="error" /><Button type="submit" :loading="saving" class="mt-2">{{ t('pro.create_patient') }}</Button></div>
    </form>

    <form v-if="mode === 'attach'" :class="card" class="mx-rise space-y-3" @submit.prevent="attach">
      <h2 class="text-h3">{{ t('pro.attach_title') }}</h2>
      <p class="text-small text-muted">{{ t('pro.attach_sub') }}</p>
      <div v-if="isAdmin">
        <label :class="label" for="a-clinic">{{ t('pro.clinic') }}</label>
        <select id="a-clinic" v-model.number="form.clinic_id" :class="field"><option :value="null" disabled>{{ t('pro.choose') }}</option><option v-for="c in clinics" :key="c.id" :value="c.id">{{ c.name }}</option></select>
      </div>
      <input v-model="code" :class="field" class="max-w-60 font-mono text-h3 tracking-[0.2em] uppercase" maxlength="6" placeholder="7K2Q9M" autocapitalize="characters" :aria-label="t('pro.family_code')" />
      <ErrorText :text="error" />
      <Button type="submit" :loading="saving">{{ t('pro.attach') }}</Button>
    </form>

    <div class="grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
      <section :class="card">
        <div class="mb-4 flex flex-wrap items-center gap-2">
          <label class="relative min-w-48 flex-1">
            <Search class="pointer-events-none absolute top-1/2 left-4 size-4 -translate-y-1/2 text-faint" aria-hidden="true" />
            <input v-model="query" :class="field" class="pl-10" :placeholder="t('pro.search')" :aria-label="t('pro.search')" />
          </label>
          <template v-if="isDoctor">
            <Chip :active="!mine" @click="mine = false; load()">{{ t('pro.all_patients') }}</Chip>
            <Chip :active="mine" @click="mine = true; load()">{{ t('pro.my_patients') }}</Chip>
          </template>
        </div>
        <div v-if="!list" class="space-y-2"><div v-for="i in 4" :key="i" class="skeleton h-16 rounded-2xl" aria-hidden="true" /></div>
        <p v-else-if="!shown.length" class="rounded-2xl bg-canvas p-4 text-small text-muted">{{ t('pro.no_patients') }}</p>
        <ul v-else class="stagger divide-y divide-line">
          <li v-for="x in shown" :key="x.family_id">
            <RouterLink :to="`/pro/patients/${x.family_id}`" class="press -mx-2 flex items-center gap-3 rounded-2xl px-2 py-3 transition-colors hover:bg-canvas">
              <span class="grid size-11 shrink-0 place-items-center rounded-2xl bg-indigo-soft text-h3 font-bold text-primary">{{ x.elder_name.charAt(0) }}</span>
              <span class="min-w-0 flex-1">
                <span class="block truncate font-semibold">{{ x.elder_name }}<span v-if="age(x.birth_year)" class="font-normal text-muted">, {{ t('pro.years', { n: age(x.birth_year) }) }}</span></span>
                <span class="block truncate text-caption text-muted">{{ [x.diagnosis, x.doctor_name, isAdmin ? x.clinic_name : null].filter(Boolean).join(' · ') || '—' }}</span>
              </span>
              <span v-if="x.missed_week" :class="[pill, 'bg-coral text-coral-ink']">{{ t('pro.missed_n', { n: x.missed_week }) }}</span>
              <span :class="[pill, statusTone(x.phone_status)]" class="max-sm:hidden">{{ t(`pro.phone_state.${x.phone_status}`) }}</span>
            </RouterLink>
          </li>
        </ul>
      </section>

      <aside :class="card" class="self-start">
        <h2 class="mb-3 flex items-center gap-2 text-h3"><CalendarClock class="size-5 text-primary" aria-hidden="true" /> {{ t('pro.agenda') }}</h2>
        <p v-if="!agenda.length" class="text-small text-muted">{{ t('pro.agenda_empty') }}</p>
        <ul v-else class="stagger space-y-2">
          <li v-for="a in agenda" :key="a.id">
            <RouterLink :to="`/pro/patients/${a.family_id}`" class="press block rounded-2xl bg-canvas p-3 transition-colors hover:bg-surface-2">
              <p class="text-caption font-semibold text-primary tabular">{{ dt(a.at) }}</p>
              <p class="truncate text-small font-semibold">{{ a.title }}</p>
              <p class="truncate text-caption text-muted">{{ a.elder_name }}{{ a.place ? ` · ${a.place}` : '' }}</p>
            </RouterLink>
          </li>
        </ul>
      </aside>
    </div>
  </div>
</template>
