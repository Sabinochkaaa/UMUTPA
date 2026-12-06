<script setup lang="ts">
// Карточка пациента для врача: приём лекарств за неделю, медкарта, назначения (→ напоминания в боте),
// записи и направления, анализы, контакты родных.
import { computed, onMounted, reactive, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ArrowLeft, CalendarPlus, FileText, Paperclip, Phone, Pill, Plus, Send, Trash2, X } from 'lucide-vue-next'
import { pro, errorCode, type ApptKind, type FileKind, type MedCard, type Patient } from '../../api/pro'
import { confirmDialog, haptic } from '../../composables/useTelegram'
import Button from '../../components/ui/Button.vue'
import Chip from '../../components/ui/Chip.vue'
import ErrorText from '../../components/ui/ErrorText.vue'
import Skeleton from '../../components/ui/Skeleton.vue'
import { age, area, card, d, dt, field, label, localToIso, pill } from '../../components/pro/ui'

const { t, te } = useI18n()
const route = useRoute()
const router = useRouter()
const id = Number(route.params.id)
const p = ref<Patient | null>(null)
const loadError = ref<string | null>(null)
async function load() {
  loadError.value = null
  try {
    p.value = await pro.patient(id)
    Object.assign(cardForm, p.value.card)
  } catch {
    loadError.value = t('more.load_error')
  }
}
onMounted(load)
const rel = (r: string) => (te(`relation.${r}`) ? t(`relation.${r}`) : r)
const maxBar = computed(() => Math.max(1, ...(p.value?.adherence ?? []).map((x) => x.done + x.missed)))

// медкарта
const editCard = ref(false)
const cardForm = reactive<MedCard>({ birth_year: null, diagnosis: '', stage: '', allergies: '', chronic: '', notes: '', blood_type: '' })
const savingCard = ref(false)
async function saveCard() {
  savingCard.value = true
  try {
    const c = await pro.saveCard(id, { ...cardForm, birth_year: cardForm.birth_year ? Number(cardForm.birth_year) : null })
    if (p.value) p.value.card = c
    editCard.value = false
    haptic.success()
  } catch { loadError.value = t('error.save') } finally { savingCard.value = false }
}

// лекарства
const rxOpen = ref(false)
const rx = reactive({ drug: '', dose: '', times: ['09:00'] as string[], days: '' as string | number, instructions: '', to_buy: true, urgent: true })
const newTime = ref('21:00')
const rxError = ref<string | null>(null)
const savingRx = ref(false)
function addTime() {
  if (newTime.value && !rx.times.includes(newTime.value) && rx.times.length < 6) rx.times = [...rx.times, newTime.value].sort()
}
async function prescribe() {
  rxError.value = null
  if (!rx.drug.trim() || !rx.times.length) { rxError.value = t('pro.fill_all'); return }
  savingRx.value = true
  try {
    await pro.prescribe(id, { ...rx, drug: rx.drug.trim(), days: rx.days ? Number(rx.days) : null })
    Object.assign(rx, { drug: '', dose: '', times: ['09:00'], days: '', instructions: '' })
    rxOpen.value = false
    haptic.success()
    await load()
  } catch (e) {
    rxError.value = errorCode(e) === 'validation_error' ? t('pro.check_fields') : t('error.save')
  } finally { savingRx.value = false }
}
async function stopRx(rxId: number, drug: string) {
  if (!(await confirmDialog(t('pro.stop_confirm', { drug })))) return
  await pro.patchPrescription(rxId, { active: false })
  await load()
}

// записи
const apOpen = ref(false)
const ap = reactive({ kind: 'visit' as ApptKind, title: '', place: '', at: '', notes: '', remind: true })
const apError = ref<string | null>(null)
const savingAp = ref(false)
async function book() {
  apError.value = null
  if (!ap.title.trim() || !ap.at) { apError.value = t('pro.fill_all'); return }
  savingAp.value = true
  try {
    await pro.createAppointment(id, { ...ap, title: ap.title.trim(), at: localToIso(ap.at) })
    Object.assign(ap, { title: '', place: '', at: '', notes: '' })
    apOpen.value = false
    haptic.success()
    await load()
  } catch (e) {
    apError.value = errorCode(e) === 'appointment_in_past' ? t('pro.in_past') : t('error.save')
  } finally { savingAp.value = false }
}
async function setStatus(apId: number, status: 'done' | 'canceled' | 'missed') {
  await pro.patchAppointment(apId, { status })
  await load()
}

// файлы
const fileInput = ref<HTMLInputElement | null>(null)
const fileTitle = ref('')
const fileKind = ref<FileKind>('analysis')
const uploading = ref(false)
const fileError = ref<string | null>(null)
async function onFile(e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0]
  ;(e.target as HTMLInputElement).value = ''
  if (!f) return
  fileError.value = null
  uploading.value = true
  try {
    await pro.uploadFile(id, f, f.name, fileTitle.value.trim() || f.name.slice(0, 120), fileKind.value)
    fileTitle.value = ''
    await load()
  } catch (err) {
    fileError.value = errorCode(err) === 'unsupported_media' || (err as { status?: number }).status === 415 ? t('pro.file_types') : t('error.save')
  } finally { uploading.value = false }
}
async function removeFile(fid: number) {
  if (!(await confirmDialog(t('pro.delete_file')))) return
  await pro.deleteFile(fid)
  await load()
}
async function detach() {
  if (!p.value || !(await confirmDialog(t('pro.detach_confirm', { name: p.value.patient.elder_name })))) return
  await pro.detachPatient(id)
  router.replace('/pro/patients')
}
const apTone = (st: string) => (st === 'planned' ? 'bg-indigo-soft text-primary' : st === 'done' ? 'bg-lime text-lime-ink' : 'bg-coral text-coral-ink')
</script>

<template>
  <div class="space-y-6">
    <RouterLink to="/pro/patients" class="press inline-flex items-center gap-2 text-small font-semibold text-muted"><ArrowLeft class="size-4" aria-hidden="true" /> {{ t('pro.patients_title') }}</RouterLink>
    <ErrorText :text="loadError" />
    <div v-if="!p" class="space-y-3"><Skeleton :rows="1" h="h-28" /><Skeleton :rows="1" h="h-64" /></div>
    <template v-else>
      <header :class="card" class="mx-rise flex flex-wrap items-center gap-4">
        <span class="grid size-16 shrink-0 place-items-center rounded-2xl bg-indigo-soft text-display font-bold text-primary">{{ p.patient.elder_name.charAt(0) }}</span>
        <div class="min-w-0 flex-1 basis-52">
          <h1 class="text-h1">{{ p.patient.elder_name }}</h1>
          <p class="mt-1 text-small text-muted">
            {{ [age(p.card.birth_year) ? t('pro.years', { n: age(p.card.birth_year) }) : null, p.card.diagnosis, p.patient.doctor_name ? t('pro.doctor_is', { name: p.patient.doctor_name }) : null].filter(Boolean).join(' · ') }}
          </p>
          <p class="mt-1 text-caption text-faint">{{ t('pro.family_code') }}: <span class="font-mono font-semibold text-muted">{{ p.family_code }}</span> · {{ t(`pro.phone_state.${p.patient.phone_status}`) }}</p>
        </div>
        <button type="button" class="text-small font-semibold text-coral-ink hover:underline" @click="detach">{{ t('pro.detach') }}</button>
      </header>

      <div class="grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div class="space-y-6">
          <!-- лекарства -->
          <section :class="card">
            <div class="mb-4 flex items-center justify-between gap-3">
              <h2 class="flex items-center gap-2 text-h2"><Pill class="size-5 text-primary" aria-hidden="true" /> {{ t('pro.meds') }}</h2>
              <Button size="sm" variant="secondary" @click="rxOpen = !rxOpen"><Plus class="size-4" aria-hidden="true" /> {{ t('pro.prescribe') }}</Button>
            </div>
            <form v-if="rxOpen" class="mb-5 grid gap-3 rounded-2xl bg-canvas p-4 sm:grid-cols-2" @submit.prevent="prescribe">
              <div><label :class="label" for="rx-drug">{{ t('pro.drug') }}</label><input id="rx-drug" v-model="rx.drug" :class="field" placeholder="Мемантин" maxlength="80" /></div>
              <div><label :class="label" for="rx-dose">{{ t('pro.dose') }}</label><input id="rx-dose" v-model="rx.dose" :class="field" placeholder="10 мг, 1 таб." maxlength="60" /></div>
              <div class="sm:col-span-2">
                <span :class="label">{{ t('pro.times') }}</span>
                <div class="flex flex-wrap items-center gap-2">
                  <span v-for="tm in rx.times" :key="tm" class="inline-flex h-10 items-center gap-1 rounded-full bg-ink pr-2 pl-4 font-mono text-small font-semibold text-on-primary tabular">
                    {{ tm }}
                    <button type="button" class="grid size-6 place-items-center rounded-full hover:bg-white/20" :aria-label="t('common.delete')" @click="rx.times = rx.times.filter((x) => x !== tm)"><X class="size-3.5" aria-hidden="true" /></button>
                  </span>
                  <input v-model="newTime" type="time" class="h-10 rounded-full border border-line bg-surface px-3 text-small" :aria-label="t('pro.times')" />
                  <Button size="sm" variant="ghost" @click="addTime"><Plus class="size-4" aria-hidden="true" /> {{ t('pro.add_time') }}</Button>
                </div>
              </div>
              <div><label :class="label" for="rx-days">{{ t('pro.course_days') }}</label><input id="rx-days" v-model="rx.days" :class="field" type="number" min="1" max="365" :placeholder="t('pro.course_forever')" /></div>
              <div><label :class="label" for="rx-ins">{{ t('pro.instructions') }}</label><input id="rx-ins" v-model="rx.instructions" :class="field" :placeholder="t('pro.instructions_ph')" maxlength="300" /></div>
              <label class="flex items-center gap-2 text-small"><input v-model="rx.to_buy" type="checkbox" class="size-5 accent-[var(--color-primary)]" /> {{ t('pro.to_buy') }}</label>
              <label class="flex items-center gap-2 text-small"><input v-model="rx.urgent" type="checkbox" class="size-5 accent-[var(--color-primary)]" /> {{ t('pro.urgent') }}</label>
              <p class="text-caption text-muted sm:col-span-2">{{ t('pro.rx_hint') }}</p>
              <div class="sm:col-span-2"><ErrorText :text="rxError" /><Button type="submit" :loading="savingRx">{{ t('pro.prescribe') }}</Button></div>
            </form>
            <p v-if="!p.prescriptions.length" class="rounded-2xl bg-canvas p-4 text-small text-muted">{{ t('pro.no_meds') }}</p>
            <ul v-else class="space-y-2">
              <li v-for="r in p.prescriptions" :key="r.id" class="rounded-2xl p-4" :class="r.active ? 'bg-canvas' : 'bg-canvas opacity-60'">
                <div class="flex flex-wrap items-start gap-2">
                  <div class="min-w-0 flex-1 basis-52">
                    <p class="font-semibold">{{ r.drug }} <span class="font-normal text-muted">{{ r.dose }}</span></p>
                    <p class="text-small text-muted tabular">{{ r.times.join(' · ') }}{{ r.instructions ? ` · ${r.instructions}` : '' }}</p>
                    <p class="text-caption text-faint">{{ d(r.start_date) }} — {{ r.end_date ? d(r.end_date) : t('pro.course_forever') }}{{ r.doctor_name ? ` · ${r.doctor_name}` : '' }}</p>
                  </div>
                  <span v-if="r.active" :class="[pill, 'bg-lime text-lime-ink']">{{ t('pro.taken_n', { n: r.taken_week }) }}</span>
                  <span v-if="r.active && r.missed_week" :class="[pill, 'bg-coral text-coral-ink']">{{ t('pro.missed_n', { n: r.missed_week }) }}</span>
                  <span v-if="r.to_buy && !r.bought_at" :class="[pill, 'bg-amber text-amber-ink']">{{ t('pro.need_buy') }}</span>
                  <span v-else-if="r.bought_at" :class="[pill, 'bg-surface-2 text-muted']">{{ t('pro.bought_by', { name: r.bought_by ?? '' }) }}</span>
                  <span v-if="!r.active" :class="[pill, 'bg-surface-2 text-muted']">{{ t('pro.stopped') }}</span>
                  <button v-if="r.active" type="button" class="text-small font-semibold text-coral-ink hover:underline" @click="stopRx(r.id, r.drug)">{{ t('pro.stop') }}</button>
                </div>
              </li>
            </ul>
          </section>

          <!-- записи -->
          <section :class="card">
            <div class="mb-4 flex items-center justify-between gap-3">
              <h2 class="flex items-center gap-2 text-h2"><CalendarPlus class="size-5 text-primary" aria-hidden="true" /> {{ t('pro.appointments') }}</h2>
              <Button size="sm" variant="secondary" @click="apOpen = !apOpen"><Plus class="size-4" aria-hidden="true" /> {{ t('pro.book') }}</Button>
            </div>
            <form v-if="apOpen" class="mb-5 grid gap-3 rounded-2xl bg-canvas p-4 sm:grid-cols-2" @submit.prevent="book">
              <div class="flex flex-wrap gap-2 sm:col-span-2">
                <Chip v-for="k in (['visit', 'referral', 'test'] as ApptKind[])" :key="k" :active="ap.kind === k" @click="ap.kind = k">{{ t(`pro.kind.${k}`) }}</Chip>
              </div>
              <div class="sm:col-span-2"><label :class="label" for="ap-title">{{ t('pro.appt_title') }}</label><input id="ap-title" v-model="ap.title" :class="field" :placeholder="t(`pro.kind_ph.${ap.kind}`)" maxlength="120" /></div>
              <div><label :class="label" for="ap-at">{{ t('pro.when') }}</label><input id="ap-at" v-model="ap.at" :class="field" type="datetime-local" /></div>
              <div><label :class="label" for="ap-place">{{ t('pro.where') }}</label><input id="ap-place" v-model="ap.place" :class="field" :placeholder="t('pro.where_ph')" maxlength="160" /></div>
              <div class="sm:col-span-2"><label :class="label" for="ap-notes">{{ t('pro.notes_for_family') }}</label><input id="ap-notes" v-model="ap.notes" :class="field" :placeholder="t('pro.notes_ph')" maxlength="500" /></div>
              <label class="flex items-center gap-2 text-small sm:col-span-2"><input v-model="ap.remind" type="checkbox" class="size-5 accent-[var(--color-primary)]" /> {{ t('pro.remind_2h') }}</label>
              <div class="sm:col-span-2"><ErrorText :text="apError" /><Button type="submit" :loading="savingAp">{{ t('pro.book') }}</Button></div>
            </form>
            <p v-if="!p.appointments.length" class="rounded-2xl bg-canvas p-4 text-small text-muted">{{ t('pro.no_appts') }}</p>
            <ul v-else class="space-y-2">
              <li v-for="a in p.appointments" :key="a.id" class="flex flex-wrap items-center gap-2 rounded-2xl bg-canvas p-4">
                <div class="min-w-0 flex-1 basis-52">
                  <p class="text-caption font-semibold text-primary tabular">{{ dt(a.at) }} · {{ t(`pro.kind.${a.kind}`) }}</p>
                  <p class="font-semibold">{{ a.title }}</p>
                  <p v-if="a.place || a.notes" class="text-small text-muted">{{ [a.place, a.notes].filter(Boolean).join(' · ') }}</p>
                </div>
                <span :class="[pill, apTone(a.status)]">{{ t(`pro.appt_status.${a.status}`) }}</span>
                <template v-if="a.status === 'planned'">
                  <button type="button" class="text-small font-semibold text-lime-ink hover:underline" @click="setStatus(a.id, 'done')">{{ t('pro.came') }}</button>
                  <button type="button" class="text-small font-semibold text-coral-ink hover:underline" @click="setStatus(a.id, 'missed')">{{ t('pro.not_came') }}</button>
                  <button type="button" class="text-small font-semibold text-muted hover:underline" @click="setStatus(a.id, 'canceled')">{{ t('common.cancel') }}</button>
                </template>
              </li>
            </ul>
          </section>

          <!-- анализы -->
          <section :class="card">
            <h2 class="mb-4 flex items-center gap-2 text-h2"><FileText class="size-5 text-primary" aria-hidden="true" /> {{ t('pro.files') }}</h2>
            <div class="mb-4 flex flex-wrap items-end gap-2">
              <input v-model="fileTitle" :class="field" class="min-w-48 flex-1" :placeholder="t('pro.file_title_ph')" maxlength="120" :aria-label="t('pro.file_title_ph')" />
              <select v-model="fileKind" class="h-12 rounded-2xl border-[1.5px] border-line bg-surface px-3" :aria-label="t('pro.file_kind')">
                <option v-for="k in (['analysis', 'conclusion', 'referral', 'other'] as FileKind[])" :key="k" :value="k">{{ t(`pro.file.${k}`) }}</option>
              </select>
              <Button variant="secondary" :loading="uploading" @click="fileInput?.click()"><Paperclip class="size-4" aria-hidden="true" /> {{ t('pro.upload') }}</Button>
              <input ref="fileInput" type="file" accept="application/pdf,image/*" class="hidden" @change="onFile" />
            </div>
            <ErrorText :text="fileError" />
            <p v-if="!p.files.length" class="rounded-2xl bg-canvas p-4 text-small text-muted">{{ t('pro.no_files') }}</p>
            <ul v-else class="divide-y divide-line">
              <li v-for="f in p.files" :key="f.id" class="flex items-center gap-3 py-3">
                <FileText class="size-5 shrink-0 text-muted" aria-hidden="true" />
                <div class="min-w-0 flex-1 basis-52">
                  <a v-if="f.url" :href="f.url" target="_blank" rel="noopener" class="block truncate font-semibold text-primary hover:underline">{{ f.title }}</a>
                  <p v-else class="truncate font-semibold">{{ f.title }}</p>
                  <p class="text-caption text-muted">{{ t(`pro.file.${f.kind}`) }} · {{ d(f.created_at) }}{{ f.author ? ` · ${f.author}` : ` · ${t('pro.from_family')}` }}</p>
                </div>
                <button type="button" class="press grid size-9 place-items-center rounded-full text-muted hover:bg-surface-2" :aria-label="t('common.delete')" @click="removeFile(f.id)"><Trash2 class="size-4" aria-hidden="true" /></button>
              </li>
            </ul>
          </section>
        </div>

        <aside class="stagger space-y-6">
          <!-- приём за неделю -->
          <section :class="card">
            <h2 class="mb-3 text-h3">{{ t('pro.adherence') }}</h2>
            <div class="flex h-28 items-end gap-2" role="img" :aria-label="t('pro.adherence')">
              <div v-for="(x, i) in p.adherence" :key="x.date" class="flex flex-1 flex-col items-center gap-1">
                <div class="bar-grow flex w-full flex-1 flex-col justify-end gap-0.5" :style="{ '--d': `${150 + i * 50}ms` }">
                  <div v-if="x.missed" class="w-full rounded-md bg-coral-strong" :style="{ height: `${(x.missed / maxBar) * 100}%` }" :title="`${x.missed}`" />
                  <div v-if="x.done" class="w-full rounded-md bg-lime-ink" :style="{ height: `${(x.done / maxBar) * 100}%` }" :title="`${x.done}`" />
                  <div v-if="!x.done && !x.missed" class="h-1 w-full rounded-md bg-surface-2" />
                </div>
                <span class="text-[0.7rem] text-faint tabular">{{ x.date.slice(8) }}</span>
              </div>
            </div>
            <p class="mt-2 flex gap-4 text-caption text-muted">
              <span class="flex items-center gap-1"><span class="size-2.5 rounded-sm bg-lime-ink" />{{ t('pro.taken') }}</span>
              <span class="flex items-center gap-1"><span class="size-2.5 rounded-sm bg-coral-strong" />{{ t('pro.missed') }}</span>
            </p>
          </section>

          <!-- медкарта -->
          <section :class="card">
            <div class="mb-3 flex items-center justify-between">
              <h2 class="text-h3">{{ t('pro.med_card') }}</h2>
              <button type="button" class="text-small font-semibold text-primary" @click="editCard = !editCard">{{ editCard ? t('common.cancel') : t('common.edit') }}</button>
            </div>
            <form v-if="editCard" class="space-y-3" @submit.prevent="saveCard">
              <div><label :class="label" for="mc-year">{{ t('pro.birth_year') }}</label><input id="mc-year" v-model="cardForm.birth_year" :class="field" type="number" min="1900" max="2100" /></div>
              <div><label :class="label" for="mc-dx">{{ t('pro.diagnosis') }}</label><input id="mc-dx" v-model="cardForm.diagnosis" :class="field" maxlength="500" /></div>
              <div><label :class="label" for="mc-stage">{{ t('pro.stage') }}</label><input id="mc-stage" v-model="cardForm.stage" :class="field" maxlength="20" :placeholder="t('pro.stage_ph')" /></div>
              <div><label :class="label" for="mc-all">{{ t('pro.allergies') }}</label><input id="mc-all" v-model="cardForm.allergies" :class="field" maxlength="500" /></div>
              <div><label :class="label" for="mc-chr">{{ t('pro.chronic') }}</label><input id="mc-chr" v-model="cardForm.chronic" :class="field" maxlength="500" /></div>
              <div><label :class="label" for="mc-bt">{{ t('pro.blood_type') }}</label><input id="mc-bt" v-model="cardForm.blood_type" :class="field" maxlength="12" placeholder="A(II) Rh+" /></div>
              <div><label :class="label" for="mc-notes">{{ t('pro.notes') }}</label><textarea id="mc-notes" v-model="cardForm.notes" :class="area" maxlength="2000" /></div>
              <Button type="submit" size="sm" :loading="savingCard">{{ t('common.save') }}</Button>
            </form>
            <dl v-else class="space-y-2 text-small">
              <div v-for="k in (['diagnosis', 'stage', 'allergies', 'chronic', 'blood_type', 'notes'] as const)" :key="k">
                <dt class="text-caption text-muted">{{ t(`pro.${k}`) }}</dt>
                <dd class="whitespace-pre-line">{{ p.card[k] || '—' }}</dd>
              </div>
              <p v-if="p.card.updated_by_name" class="pt-1 text-caption text-faint">{{ t('pro.updated_by', { name: p.card.updated_by_name, date: d(p.card.updated_at) }) }}</p>
            </dl>
          </section>

          <!-- родные -->
          <section :class="card">
            <h2 class="mb-3 text-h3">{{ t('pro.relatives') }}</h2>
            <ul class="space-y-2">
              <li v-for="r in p.relatives" :key="r.id" class="flex items-center gap-3">
                <span class="grid size-9 shrink-0 place-items-center rounded-full bg-lime font-bold text-lime-ink">{{ r.name.charAt(0) }}</span>
                <span class="min-w-0 flex-1 basis-52">
                  <span class="block truncate text-small font-semibold">{{ r.name }} <Send v-if="r.telegram_linked" class="inline size-3.5 text-[#2AABEE]" aria-hidden="true" /></span>
                  <span class="block truncate text-caption text-muted">{{ rel(r.relation) }}</span>
                </span>
                <a v-if="r.phone" :href="`tel:${r.phone}`" class="press grid size-9 place-items-center rounded-full bg-indigo-soft text-primary" :aria-label="`${t('pro.call')} ${r.name}`"><Phone class="size-4" aria-hidden="true" /></a>
              </li>
            </ul>
            <p class="mt-3 text-caption text-muted">{{ t('pro.relatives_hint') }}</p>
          </section>
        </aside>
      </div>
    </template>
  </div>
</template>
