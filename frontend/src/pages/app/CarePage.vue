<script setup lang="ts">
// «Врач»: что назначил врач — лекарства (уже в расписании), что купить, записи и направления, анализы, медкарта.
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { CalendarClock, FileText, Paperclip, Pill, ShoppingCart, Stethoscope, Trash2 } from 'lucide-vue-next'
import { careApi, errorCode, type Care } from '../../api/pro'
import { confirmDialog, haptic } from '../../composables/useTelegram'
import BackHeader from '../../components/people/BackHeader.vue'
import Button from '../../components/ui/Button.vue'
import ErrorText from '../../components/ui/ErrorText.vue'
import Skeleton from '../../components/ui/Skeleton.vue'
import { card, d, dt, pill } from '../../components/pro/ui'

const { t } = useI18n()
const care = ref<Care | null>(null)
const error = ref<string | null>(null)
async function load() {
  error.value = null
  try { care.value = await careApi.care() } catch { error.value = t('more.load_error') }
}
onMounted(load)

async function bought(id: number) {
  await careApi.bought(id)
  haptic.success()
  await load()
}
const fileInput = ref<HTMLInputElement | null>(null)
const uploading = ref(false)
async function onFile(e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0]
  ;(e.target as HTMLInputElement).value = ''
  if (!f) return
  uploading.value = true
  error.value = null
  try {
    await careApi.upload(f, f.name, f.name.replace(/\.[^.]+$/, '').slice(0, 120) || t('care.analysis'), 'analysis')
    await load()
  } catch (err) {
    error.value = (err as { status?: number }).status === 415 || errorCode(err) === 'unsupported_media' ? t('pro.file_types') : t('error.save')
  } finally { uploading.value = false }
}
async function removeFile(id: number) {
  if (!(await confirmDialog(t('pro.delete_file')))) return
  await careApi.deleteFile(id)
  await load()
}
const upcoming = (c: Care) => c.appointments.filter((a) => a.status === 'planned' && new Date(a.at).getTime() > Date.now() - 3600_000).reverse()
</script>

<template>
  <div class="px-4 pt-4 lg:px-0 lg:pt-0">
    <BackHeader :title="t('care.title')" fallback="/app" />
    <ErrorText :text="error" />
    <div v-if="!care" class="space-y-3"><Skeleton v-for="i in 3" :key="i" class="h-28 rounded-card" /></div>
    <div v-else-if="!care.clinics.length && !care.prescriptions.length" :class="card" class="text-center">
      <Stethoscope class="mx-auto size-10 text-primary" aria-hidden="true" />
      <p class="mt-3 text-h3">{{ t('care.empty_title') }}</p>
      <p class="mx-auto mt-2 max-w-md text-small text-muted">{{ t('care.empty_sub') }}</p>
    </div>
    <div v-else class="space-y-5">
      <section v-if="care.clinics.length" :class="card" class="flex flex-wrap items-center gap-3">
        <span class="grid size-12 shrink-0 place-items-center rounded-2xl bg-indigo-soft text-primary"><Stethoscope class="size-6" aria-hidden="true" /></span>
        <div class="min-w-0 flex-1 basis-52">
          <p class="font-semibold">{{ care.clinics.map((c) => c.name).join(', ') }}</p>
          <p class="text-small text-muted">{{ care.doctors.map((x) => `${x.name}${x.specialty ? ` (${x.specialty})` : ''}`).join(', ') || t('care.no_doctor') }}</p>
        </div>
      </section>

      <section v-if="care.to_buy.length" class="rounded-card bg-amber p-5">
        <h2 class="mb-3 flex items-center gap-2 text-h3 text-amber-ink"><ShoppingCart class="size-5" aria-hidden="true" /> {{ t('care.to_buy') }}</h2>
        <ul class="space-y-2">
          <li v-for="r in care.to_buy" :key="r.id" class="flex items-center gap-3 rounded-2xl bg-white/70 p-3">
            <span class="min-w-0 flex-1 basis-52"><b>{{ r.drug }}</b> <span class="text-muted">{{ r.dose }}</span></span>
            <Button size="sm" variant="white" @click="bought(r.id)">{{ t('care.bought') }}</Button>
          </li>
        </ul>
      </section>

      <section :class="card">
        <h2 class="mb-1 flex items-center gap-2 text-h3"><Pill class="size-5 text-primary" aria-hidden="true" /> {{ t('care.meds') }}</h2>
        <p class="mb-3 text-caption text-muted">{{ t('care.meds_sub') }}</p>
        <p v-if="!care.prescriptions.length" class="text-small text-muted">{{ t('pro.no_meds') }}</p>
        <ul v-else class="space-y-2">
          <li v-for="r in care.prescriptions" :key="r.id" class="rounded-2xl bg-canvas p-3" :class="!r.active && 'opacity-60'">
            <div class="flex flex-wrap items-start gap-2">
              <div class="min-w-0 flex-1 basis-52">
                <p class="font-semibold">{{ r.drug }} <span class="font-normal text-muted">{{ r.dose }}</span></p>
                <p class="text-small text-muted tabular">{{ r.times.join(' · ') }}{{ r.instructions ? ` · ${r.instructions}` : '' }}</p>
                <p class="text-caption text-faint">{{ r.end_date ? t('care.until', { date: d(r.end_date) }) : t('pro.course_forever') }}{{ r.doctor_name ? ` · ${r.doctor_name}` : '' }}</p>
              </div>
              <span v-if="!r.active" :class="[pill, 'bg-surface-2 text-muted']">{{ t('pro.stopped') }}</span>
              <span v-else-if="r.missed_week" :class="[pill, 'bg-coral text-coral-ink']">{{ t('pro.missed_n', { n: r.missed_week }) }}</span>
            </div>
          </li>
        </ul>
      </section>

      <section :class="card">
        <h2 class="mb-3 flex items-center gap-2 text-h3"><CalendarClock class="size-5 text-primary" aria-hidden="true" /> {{ t('care.appointments') }}</h2>
        <p v-if="!upcoming(care).length" class="text-small text-muted">{{ t('pro.no_appts') }}</p>
        <ul v-else class="space-y-2">
          <li v-for="a in upcoming(care)" :key="a.id" class="rounded-2xl bg-canvas p-3">
            <p class="text-caption font-semibold text-primary tabular">{{ dt(a.at) }} · {{ t(`pro.kind.${a.kind}`) }}</p>
            <p class="font-semibold">{{ a.title }}</p>
            <p v-if="a.place || a.notes" class="text-small text-muted">{{ [a.place, a.notes, a.doctor_name].filter(Boolean).join(' · ') }}</p>
          </li>
        </ul>
      </section>

      <section :class="card">
        <div class="mb-3 flex items-center justify-between gap-2">
          <h2 class="flex items-center gap-2 text-h3"><FileText class="size-5 text-primary" aria-hidden="true" /> {{ t('pro.files') }}</h2>
          <Button size="sm" variant="secondary" :loading="uploading" @click="fileInput?.click()"><Paperclip class="size-4" aria-hidden="true" /> {{ t('care.add_file') }}</Button>
          <input ref="fileInput" type="file" accept="application/pdf,image/*" class="hidden" @change="onFile" />
        </div>
        <p v-if="!care.files.length" class="text-small text-muted">{{ t('pro.no_files') }}</p>
        <ul v-else class="divide-y divide-line">
          <li v-for="f in care.files" :key="f.id" class="flex items-center gap-3 py-2.5">
            <FileText class="size-5 shrink-0 text-muted" aria-hidden="true" />
            <div class="min-w-0 flex-1 basis-52">
              <a v-if="f.url" :href="f.url" target="_blank" rel="noopener" class="block truncate font-semibold text-primary hover:underline">{{ f.title }}</a>
              <p v-else class="truncate font-semibold">{{ f.title }}</p>
              <p class="text-caption text-muted">{{ t(`pro.file.${f.kind}`) }} · {{ d(f.created_at) }}{{ f.author ? ` · ${f.author}` : '' }}</p>
            </div>
            <button v-if="!f.author || care.doctors.every((x) => x.name !== f.author)" type="button" class="press grid size-9 place-items-center rounded-full text-muted hover:bg-surface-2" :aria-label="t('common.delete')" @click="removeFile(f.id)"><Trash2 class="size-4" aria-hidden="true" /></button>
          </li>
        </ul>
      </section>

      <section v-if="care.card" :class="card">
        <h2 class="mb-3 text-h3">{{ t('pro.med_card') }}</h2>
        <dl class="grid gap-3 text-small sm:grid-cols-2">
          <div v-for="k in (['diagnosis', 'allergies', 'chronic', 'notes'] as const)" :key="k">
            <dt class="text-caption text-muted">{{ t(`pro.${k}`) }}</dt>
            <dd class="whitespace-pre-line">{{ care.card[k] || '—' }}</dd>
          </div>
        </dl>
      </section>
    </div>
  </div>
</template>
