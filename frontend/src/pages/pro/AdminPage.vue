<script setup lang="ts">
// Админ: сводка по системе и поликлиники (создать поликлинику вместе с её аккаунтом).
import { onMounted, reactive, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { Building2, Plus, ShieldCheck } from 'lucide-vue-next'
import { pro, errorCode, type AdminStats, type Clinic, type NewPassword } from '../../api/pro'
import Button from '../../components/ui/Button.vue'
import ErrorText from '../../components/ui/ErrorText.vue'
import PasswordNotice from '../../components/pro/PasswordNotice.vue'
import { card, field, label } from '../../components/pro/ui'

const { t } = useI18n()
const stats = ref<AdminStats | null>(null)
const clinics = ref<Clinic[] | null>(null)
const loadError = ref<string | null>(null)
async function load() {
  loadError.value = null
  try {
    ;[stats.value, clinics.value] = await Promise.all([pro.stats(), pro.clinics()])
  } catch {
    loadError.value = t('more.load_error')
  }
}
onMounted(load)

const tiles: { key: keyof AdminStats; tone: string }[] = [
  { key: 'clinics', tone: 'bg-indigo-soft text-primary' },
  { key: 'doctors', tone: 'bg-indigo-soft text-primary' },
  { key: 'patients', tone: 'bg-lime text-lime-ink' },
  { key: 'families', tone: 'bg-lime text-lime-ink' },
  { key: 'prescriptions_active', tone: 'bg-surface-2 text-ink' },
  { key: 'appointments_upcoming', tone: 'bg-surface-2 text-ink' },
  { key: 'volunteers_active', tone: 'bg-amber text-amber-ink' },
  { key: 'volunteers_pending', tone: 'bg-coral text-coral-ink' },
  { key: 'help_requests_open', tone: 'bg-amber text-amber-ink' },
  { key: 'certificates', tone: 'bg-lime text-lime-ink' },
]

const open = ref(false)
const form = reactive({ name: '', city: 'Алматы', district: '', address: '', phone: '', login: '', account_name: '' })
const saving = ref(false)
const error = ref<string | null>(null)
const issued = ref<NewPassword | null>(null)
async function create() {
  error.value = null
  if (form.name.trim().length < 2 || form.login.trim().length < 3) { error.value = t('pro.fill_all'); return }
  saving.value = true
  try {
    const r = await pro.createClinic({ ...form, login: form.login.trim().toLowerCase(), account_name: form.account_name || undefined })
    issued.value = r.account
    Object.assign(form, { name: '', district: '', address: '', phone: '', login: '', account_name: '' })
    open.value = false
    await load()
  } catch (e) {
    const c = errorCode(e)
    error.value = c === 'login_taken' ? t('pro.login_taken') : c === 'validation_error' ? t('pro.check_fields') : t('error.save')
  } finally {
    saving.value = false
  }
}
async function toggle(c: Clinic) {
  await pro.patchClinic(c.id, { active: !c.active })
  await load()
}
</script>

<template>
  <div class="space-y-6">
    <header class="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 class="text-h1">{{ t('pro.admin_title') }}</h1>
        <p class="mt-1 text-small text-muted">{{ t('pro.admin_sub') }}</p>
      </div>
      <span v-if="stats" class="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-caption font-semibold" :class="stats.rls ? 'bg-lime text-lime-ink' : 'bg-coral text-coral-ink'">
        <ShieldCheck class="size-4" aria-hidden="true" /> {{ stats.rls ? t('pro.rls_on') : t('pro.rls_off') }}
      </span>
    </header>
    <ErrorText :text="loadError" />

    <section class="stagger grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
      <template v-if="stats">
        <div v-for="x in tiles" :key="x.key" class="lift rounded-card p-4" :class="x.tone">
          <p v-count="(stats[x.key] as number)" class="text-display tabular">{{ stats[x.key] as number }}</p>
          <p class="mt-1 text-caption font-semibold opacity-80">{{ t(`pro.stat.${x.key}`) }}</p>
        </div>
      </template>
      <template v-else><div v-for="i in 10" :key="i" class="skeleton h-24 rounded-card" aria-hidden="true" /></template>
    </section>

    <PasswordNotice v-if="issued" :name="issued.staff.name" :login="issued.staff.login" :password="issued.password" @close="issued = null" />

    <section :class="card">
      <div class="mb-4 flex items-center justify-between gap-3">
        <h2 class="flex items-center gap-2 text-h2"><Building2 class="size-5 text-primary" aria-hidden="true" /> {{ t('pro.clinics') }}</h2>
        <Button size="sm" variant="secondary" @click="open = !open"><Plus class="size-4" aria-hidden="true" /> {{ t('pro.add_clinic') }}</Button>
      </div>

      <form v-if="open" class="mx-rise mb-6 grid gap-3 rounded-2xl bg-canvas p-4 sm:grid-cols-2" @submit.prevent="create">
        <div class="sm:col-span-2"><label :class="label" for="c-name">{{ t('pro.clinic_name') }}</label><input id="c-name" v-model="form.name" :class="field" :placeholder="t('pro.clinic_name_ph')" maxlength="120" /></div>
        <div><label :class="label" for="c-city">{{ t('pro.city') }}</label><input id="c-city" v-model="form.city" :class="field" maxlength="60" /></div>
        <div><label :class="label" for="c-district">{{ t('pro.district') }}</label><input id="c-district" v-model="form.district" :class="field" maxlength="80" /></div>
        <div><label :class="label" for="c-address">{{ t('pro.address') }}</label><input id="c-address" v-model="form.address" :class="field" maxlength="200" /></div>
        <div><label :class="label" for="c-phone">{{ t('pro.phone') }}</label><input id="c-phone" v-model="form.phone" :class="field" type="tel" maxlength="20" /></div>
        <div><label :class="label" for="c-login">{{ t('pro.clinic_login') }}</label><input id="c-login" v-model="form.login" :class="field" autocapitalize="none" spellcheck="false" placeholder="pk12" maxlength="60" /></div>
        <div><label :class="label" for="c-acc">{{ t('pro.account_name') }}</label><input id="c-acc" v-model="form.account_name" :class="field" :placeholder="t('pro.account_name_ph')" maxlength="80" /></div>
        <div class="sm:col-span-2">
          <ErrorText :text="error" />
          <Button type="submit" :loading="saving" class="mt-2">{{ t('pro.create_clinic') }}</Button>
        </div>
      </form>

      <div v-if="!clinics" class="space-y-2"><div v-for="i in 3" :key="i" class="skeleton h-16 rounded-2xl" aria-hidden="true" /></div>
      <p v-else-if="!clinics.length" class="rounded-2xl bg-canvas p-4 text-small text-muted">{{ t('pro.no_clinics') }}</p>
      <ul v-else class="divide-y divide-line">
        <li v-for="c in clinics" :key="c.id" class="row-hover flex flex-wrap items-center gap-3 py-3">
          <div class="min-w-0 flex-1 basis-52">
            <p class="font-semibold" :class="!c.active && 'text-faint line-through'">{{ c.name }}</p>
            <p class="text-caption text-muted">{{ [c.city, c.district, c.address].filter(Boolean).join(' · ') }}</p>
          </div>
          <span class="text-caption text-muted tabular">{{ t('pro.clinic_counts', { d: c.doctors, p: c.patients, v: c.volunteers }) }}</span>
          <RouterLink :to="{ path: '/pro/team', query: { clinic: c.id } }" class="text-small font-semibold text-primary">{{ t('pro.nav_team') }}</RouterLink>
          <button type="button" class="text-small font-semibold text-muted hover:text-ink" @click="toggle(c)">{{ c.active ? t('pro.deactivate') : t('pro.activate') }}</button>
        </li>
      </ul>
    </section>
  </div>
</template>
