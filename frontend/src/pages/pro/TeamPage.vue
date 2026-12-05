<script setup lang="ts">
// Сотрудники. Админ: все, назначает роли и поликлиники. Поликлиника: свои врачи и волонтёры на проверку.
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { Check, KeyRound, Plus, Ban, Send, UserCheck } from 'lucide-vue-next'
import { pro, errorCode, type Clinic, type NewPassword, type Role, type Staff } from '../../api/pro'
import { useProSession } from '../../stores/pro'
import { confirmDialog } from '../../composables/useTelegram'
import Button from '../../components/ui/Button.vue'
import Chip from '../../components/ui/Chip.vue'
import ErrorText from '../../components/ui/ErrorText.vue'
import Skeleton from '../../components/ui/Skeleton.vue'
import PasswordNotice from '../../components/pro/PasswordNotice.vue'
import { card, d, field, label, pill } from '../../components/pro/ui'

const { t } = useI18n()
const route = useRoute()
const s = useProSession()
const isAdmin = computed(() => s.me?.role === 'admin')
const staff = ref<Staff[] | null>(null)
const clinics = ref<Clinic[]>([])
const filter = ref<'all' | Role | 'pending'>('all')
const clinicFilter = ref<number | null>(typeof route.query.clinic === 'string' ? Number(route.query.clinic) : null)
const loadError = ref<string | null>(null)

async function load() {
  loadError.value = null
  try {
    ;[staff.value, clinics.value] = await Promise.all([
      pro.staff(isAdmin.value && clinicFilter.value ? { clinic_id: clinicFilter.value } : {}),
      pro.clinics(),
    ])
  } catch {
    loadError.value = t('more.load_error')
  }
}
onMounted(load)
watch(clinicFilter, load)

const pending = computed(() => (staff.value ?? []).filter((x) => x.role === 'volunteer' && x.status === 'pending'))
const shown = computed(() => (staff.value ?? []).filter((x) =>
  filter.value === 'all' ? true : filter.value === 'pending' ? x.status === 'pending' : x.role === filter.value))
const roles: Role[] = ['admin', 'clinic', 'doctor', 'volunteer']

// новый сотрудник
const open = ref(false)
const form = reactive({ role: 'doctor' as Role, name: '', login: '', specialty: '', phone: '', clinic_id: null as number | null })
const saving = ref(false)
const error = ref<string | null>(null)
const issued = ref<NewPassword | null>(null)
async function create() {
  error.value = null
  if (!form.name.trim() || form.login.trim().length < 3) { error.value = t('pro.fill_all'); return }
  saving.value = true
  try {
    issued.value = await pro.createStaff({ ...form, login: form.login.trim().toLowerCase(), clinic_id: isAdmin.value ? form.clinic_id : undefined })
    Object.assign(form, { name: '', login: '', specialty: '', phone: '' })
    open.value = false
    await load()
  } catch (e) {
    const c = errorCode(e)
    error.value = c === 'login_taken' ? t('pro.login_taken') : c === 'clinic_required' ? t('pro.clinic_required') : c === 'validation_error' ? t('pro.check_fields') : t('error.save')
  } finally {
    saving.value = false
  }
}

const busy = ref<number | null>(null)
async function act(x: Staff, fn: () => Promise<unknown>) {
  busy.value = x.id
  try { await fn(); await load() } catch (e) { loadError.value = errorCode(e) === 'self_change' ? t('pro.self_change') : t('error.save') } finally { busy.value = null }
}
const verify = (x: Staff, action: 'approve' | 'block') => act(x, () => pro.verifyVolunteer(x.id, action))
const setRole = (x: Staff, role: Role) => act(x, () => pro.patchStaff(x.id, { role, ...(role === 'admin' ? {} : { clinic_id: x.clinic_id ?? clinics.value[0]?.id }) }))
const setClinic = (x: Staff, clinic_id: number) => act(x, () => pro.patchStaff(x.id, { clinic_id }))
async function block(x: Staff) {
  const next = x.status === 'blocked' ? 'active' : 'blocked'
  if (next === 'blocked' && !(await confirmDialog(t('pro.block_confirm', { name: x.name })))) return
  await act(x, () => pro.patchStaff(x.id, { status: next }))
}
async function reset(x: Staff) {
  if (!(await confirmDialog(t('pro.reset_confirm', { name: x.name })))) return
  await act(x, async () => { issued.value = await pro.resetPassword(x.id) })
}
const tone = (st: string) => (st === 'active' ? 'bg-lime text-lime-ink' : st === 'pending' ? 'bg-amber text-amber-ink' : 'bg-coral text-coral-ink')
</script>

<template>
  <div class="space-y-6">
    <header class="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 class="text-h1">{{ t('pro.team_title') }}</h1>
        <p class="mt-1 text-small text-muted">{{ isAdmin ? t('pro.team_sub_admin') : t('pro.team_sub_clinic') }}</p>
      </div>
      <Button size="sm" @click="open = !open"><Plus class="size-4" aria-hidden="true" /> {{ isAdmin ? t('pro.add_staff') : t('pro.add_doctor') }}</Button>
    </header>
    <ErrorText :text="loadError" />
    <PasswordNotice v-if="issued" :name="issued.staff.name" :login="issued.staff.login" :password="issued.password" @close="issued = null" />

    <form v-if="open" :class="card" class="grid gap-3 sm:grid-cols-2" @submit.prevent="create">
      <div v-if="isAdmin">
        <label :class="label" for="s-role">{{ t('pro.role_label') }}</label>
        <select id="s-role" v-model="form.role" :class="field"><option v-for="r in roles" :key="r" :value="r">{{ t(`pro.role.${r}`) }}</option></select>
      </div>
      <div v-if="isAdmin && form.role !== 'admin'">
        <label :class="label" for="s-clinic">{{ t('pro.clinic') }}</label>
        <select id="s-clinic" v-model.number="form.clinic_id" :class="field">
          <option :value="null" disabled>{{ t('pro.choose') }}</option>
          <option v-for="c in clinics" :key="c.id" :value="c.id">{{ c.name }}</option>
        </select>
      </div>
      <div><label :class="label" for="s-name">{{ t('pro.full_name') }}</label><input id="s-name" v-model="form.name" :class="field" maxlength="80" /></div>
      <div><label :class="label" for="s-spec">{{ t('pro.specialty') }}</label><input id="s-spec" v-model="form.specialty" :class="field" :placeholder="t('pro.specialty_ph')" maxlength="60" /></div>
      <div><label :class="label" for="s-login">{{ t('pro.login_label') }}</label><input id="s-login" v-model="form.login" :class="field" autocapitalize="none" spellcheck="false" placeholder="nevrolog.akhmetova" maxlength="60" /></div>
      <div><label :class="label" for="s-phone">{{ t('pro.phone') }}</label><input id="s-phone" v-model="form.phone" :class="field" type="tel" maxlength="20" /></div>
      <div class="sm:col-span-2">
        <p class="text-caption text-muted">{{ t('pro.password_hint') }}</p>
        <ErrorText :text="error" />
        <Button type="submit" :loading="saving" class="mt-2">{{ t('pro.create') }}</Button>
      </div>
    </form>

    <section v-if="pending.length" :class="card" class="ring-2 ring-amber">
      <h2 class="mb-3 flex items-center gap-2 text-h3"><UserCheck class="size-5 text-amber-ink" aria-hidden="true" /> {{ t('pro.pending_volunteers', { n: pending.length }) }}</h2>
      <ul class="space-y-3">
        <li v-for="x in pending" :key="x.id" class="rounded-2xl bg-canvas p-4">
          <p class="font-semibold">{{ x.name }} <span class="font-normal text-muted">· {{ x.district }} · {{ x.phone }}</span></p>
          <p v-if="x.about" class="mt-1 text-small text-muted">{{ x.about }}</p>
          <p class="mt-1 text-caption text-faint">{{ t('pro.signed_up', { date: d(x.created_at) }) }}</p>
          <div class="mt-3 flex gap-2">
            <Button size="sm" variant="lime" :loading="busy === x.id" @click="verify(x, 'approve')"><Check class="size-4" aria-hidden="true" /> {{ t('pro.approve') }}</Button>
            <Button size="sm" variant="danger" :disabled="busy === x.id" @click="verify(x, 'block')">{{ t('pro.reject') }}</Button>
          </div>
        </li>
      </ul>
    </section>

    <section :class="card">
      <div class="no-scrollbar -mx-1 mb-4 flex gap-2 overflow-x-auto px-1">
        <Chip :active="filter === 'all'" @click="filter = 'all'">{{ t('filter.all') }}</Chip>
        <Chip v-for="r in (isAdmin ? roles : ['doctor', 'volunteer'] as Role[])" :key="r" :active="filter === r" @click="filter = r">{{ t(`pro.roles.${r}`) }}</Chip>
        <select v-if="isAdmin" v-model="clinicFilter" class="h-10 shrink-0 rounded-full border border-line bg-surface px-3 text-small" :aria-label="t('pro.clinic')">
          <option :value="null">{{ t('pro.all_clinics') }}</option>
          <option v-for="c in clinics" :key="c.id" :value="c.id">{{ c.name }}</option>
        </select>
      </div>
      <div v-if="!staff" class="space-y-2"><Skeleton v-for="i in 4" :key="i" class="h-16 rounded-2xl" /></div>
      <p v-else-if="!shown.length" class="rounded-2xl bg-canvas p-4 text-small text-muted">{{ t('pro.nobody') }}</p>
      <ul v-else class="divide-y divide-line">
        <li v-for="x in shown" :key="x.id" class="flex flex-wrap items-center gap-x-3 gap-y-2 py-3">
          <span class="grid size-10 shrink-0 place-items-center rounded-full bg-indigo-soft font-bold text-primary">{{ x.name.charAt(0) }}</span>
          <div class="min-w-0 flex-1 basis-52">
            <p class="truncate font-semibold">{{ x.name }} <Send v-if="x.telegram_linked" class="inline size-3.5 text-[#2AABEE]" aria-hidden="true" /></p>
            <p class="truncate text-caption text-muted">{{ [x.specialty, x.clinic_name, x.login ? `@${x.login}` : null].filter(Boolean).join(' · ') }}</p>
          </div>
          <span :class="[pill, tone(x.status)]">{{ t(`pro.status.${x.status}`) }}</span>
          <select v-if="isAdmin && x.id !== s.me?.id" :value="x.role" class="h-9 rounded-full border border-line bg-surface px-3 text-small" :aria-label="t('pro.role_label')" @change="setRole(x, ($event.target as HTMLSelectElement).value as Role)">
            <option v-for="r in roles" :key="r" :value="r">{{ t(`pro.role.${r}`) }}</option>
          </select>
          <span v-else :class="[pill, 'bg-indigo-soft text-primary']">{{ t(`pro.role.${x.role}`) }}</span>
          <select v-if="isAdmin && x.role !== 'admin'" :value="x.clinic_id ?? ''" class="h-9 max-w-44 rounded-full border border-line bg-surface px-3 text-small" :aria-label="t('pro.clinic')" @change="setClinic(x, Number(($event.target as HTMLSelectElement).value))">
            <option v-for="c in clinics" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select>
          <template v-if="x.id !== s.me?.id && (isAdmin || (x.role !== 'clinic' && x.role !== 'admin'))">
            <button v-if="x.login" type="button" class="press grid size-9 place-items-center rounded-full text-muted hover:bg-surface-2" :title="t('pro.reset_password')" :aria-label="t('pro.reset_password')" @click="reset(x)"><KeyRound class="size-4" aria-hidden="true" /></button>
            <button type="button" class="press grid size-9 place-items-center rounded-full hover:bg-surface-2" :class="x.status === 'blocked' ? 'text-lime-ink' : 'text-coral-ink'" :title="x.status === 'blocked' ? t('pro.unblock') : t('pro.block')" :aria-label="x.status === 'blocked' ? t('pro.unblock') : t('pro.block')" @click="block(x)"><Ban class="size-4" aria-hidden="true" /></button>
          </template>
        </li>
      </ul>
    </section>
  </div>
</template>
