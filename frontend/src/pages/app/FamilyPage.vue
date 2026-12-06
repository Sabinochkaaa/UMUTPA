<script setup lang="ts">
// 4.13 Семья и настройки: близкий, голос озвучки, ссылка для телефона + QR (и новая ссылка), родственники,
// мой телефон, язык интерфейса, «Дополнительно», данные семьи (выгрузка, выход из семьи, удаление), выход.
import { computed, reactive, ref, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { CalendarPlus, HandHeart, Stethoscope, Check, ChevronDown, Copy, Download, LogOut, Mail, RefreshCw, Send, Trash2, UserMinus, UserPlus } from 'lucide-vue-next'
import { api, ApiError } from '../../api'
import type { Family, Lang, Voice, VoiceId } from '../../api/types'
import { useSession } from '../../stores/session'
import { SITE_LANGS, serverLang, setUiLang, type SiteLang } from '../../i18n'
import { confirmDialog, haptic, inTelegram, inviteLink, useMainButton } from '../../composables/useTelegram'
import Button from '../../components/ui/Button.vue'
import Chip from '../../components/ui/Chip.vue'
import Toggle from '../../components/ui/Toggle.vue'
import ErrorText from '../../components/ui/ErrorText.vue'
import Skeleton from '../../components/ui/Skeleton.vue'
import BackHeader from '../../components/people/BackHeader.vue'
import ElderPhoneLink from '../../components/people/ElderPhoneLink.vue'
import VoicePicker from '../../components/people/VoicePicker.vue'
import { copyText, shareOrCopy } from '../../components/people/share'

const { t, te, locale } = useI18n()
const router = useRouter()
const session = useSession()

const LANGS: { v: Lang; label: string }[] = [
  { v: 'kk', label: 'Қазақша' }, { v: 'ru', label: 'Русский' }, { v: 'tr', label: 'Türkçe' }, { v: 'en', label: 'English' },
]
const MINUTES = [5, 10, 15, 20, 30, 45, 60]

type Form = Pick<Family, 'elder_name' | 'language' | 'notes' | 'miss_minutes_urgent' | 'miss_minutes_normal' | 'offline_minutes' | 'tz' | 'demo_mode'> & { phone: string; email: string; elder_email: string }
const form = reactive<Form>({ elder_name: '', language: 'kk', notes: '', miss_minutes_urgent: 15, miss_minutes_normal: 30, offline_minutes: 5, tz: 'Asia/Almaty', demo_mode: false, phone: '', email: '', elder_email: '' })
const initial = ref('')
const loadError = ref<string | null>(null)
const saving = ref(false)
const saved = ref(false)
const saveError = ref<string | null>(null)
const advanced = ref(false)
const invited = ref(false)

function fill(f: Family) {
  Object.assign(form, {
    elder_name: f.elder_name, language: f.language, notes: f.notes, miss_minutes_urgent: f.miss_minutes_urgent,
    miss_minutes_normal: f.miss_minutes_normal, offline_minutes: f.offline_minutes, tz: f.tz, demo_mode: f.demo_mode,
    phone: f.me.phone ?? '', email: f.me.email ?? '', elder_email: f.elder_email ?? '',
  })
  initial.value = JSON.stringify(form)
}
async function load() {
  loadError.value = null
  try {
    fill(session.family ?? (await session.loadFamily()))
    session.loadFamily().then(fill).catch(() => undefined) // тихо обновить
  } catch {
    loadError.value = t('more.load_error')
  }
}
load()

const family = computed(() => session.family)
const dirty = computed(() => !!initial.value && JSON.stringify(form) !== initial.value)
watch(dirty, (d) => { if (d) saved.value = false })

// телефон для кнопки «Позвонить» на экране пожилого; пусто — кнопки с моим номером не будет
const PHONE = /^\+?[0-9 ()-]{6,20}$/
const phoneError = computed(() => (form.phone.trim() && !PHONE.test(form.phone.trim()) ? t('family.phone_invalid') : null))
// почта: вход без кода и письма об оповещениях, если нет Telegram
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/
const emailError = computed(() => (form.email.trim() && !EMAIL.test(form.email.trim()) ? t('auth.email_invalid') : null))
const elderEmailError = computed(() => (form.elder_email.trim() && !EMAIL.test(form.elder_email.trim()) ? t('auth.email_invalid') : null))

// календарь: ICS-подписка (webcal) и Google Календарь
const calUrl = computed(() => (family.value?.calendar_url ? `${location.origin}${family.value.calendar_url}` : ''))
const webcal = computed(() => calUrl.value.replace(/^https?:/, 'webcal:'))
const googleCal = computed(() => `https://calendar.google.com/calendar/r?cid=${encodeURIComponent(webcal.value)}`)
const calCopied = ref(false)
async function copyCal() {
  if (await copyText(calUrl.value)) { calCopied.value = true; haptic.success(); setTimeout(() => (calCopied.value = false), 2000) }
}

async function save() {
  if (!dirty.value || saving.value || !form.elder_name.trim() || phoneError.value || emailError.value || elderEmailError.value) return
  saving.value = true
  saveError.value = null
  try {
    const f = await api.patchFamily({ ...form, elder_name: form.elder_name.trim(), phone: form.phone.trim() || null, email: form.email.trim() || null, elder_email: form.elder_email.trim() })
    session.family = f
    fill(f)
    saved.value = true
    haptic.success()
  } catch (e) {
    haptic.error()
    saveError.value = e instanceof ApiError && e.status === 0 ? t('error.network')
      : e instanceof ApiError && e.status === 409 ? t('family.email_taken') : t('error.save')
  } finally {
    saving.value = false
  }
}

// язык интерфейса сохраняется сразу
async function setLang(v: SiteLang) {
  if (v === locale.value) return
  setUiLang(v)
  try {
    // сервер хранит язык оповещений (казахский или русский)
    const f = await api.patchFamily({ ui_language: serverLang(v) })
    session.family = f
  } catch {
    saveError.value = t('error.save')
  }
}

// голос озвучки: сохраняется сразу, как язык интерфейса
const voices = ref<Voice[]>([])
const voiceSaving = ref<VoiceId | null>(null)
const voiceNote = ref<string | null>(null)
api.voices().then((v) => (voices.value = v)).catch(() => undefined)
const voice = computed<VoiceId>(() => family.value?.voice ?? 'matilda')
async function setVoice(v: VoiceId) {
  if (voiceSaving.value) return
  voiceSaving.value = v
  voiceNote.value = null
  try {
    session.family = await api.patchFamily({ voice: v })
    voiceNote.value = t('family.voice_saved')
    haptic.success()
  } catch (e) {
    haptic.error()
    voiceNote.value = e instanceof ApiError && e.status === 0 ? t('error.network') : t('error.save')
  } finally {
    voiceSaving.value = null
  }
}

const examples = computed(() => t('family.notes_examples').split(' · '))
function addNote(x: string) {
  if (form.notes.includes(x)) return
  form.notes = form.notes.trim() ? `${form.notes.trim().replace(/[;,]$/, '')}; ${x}` : x
}

const elderUrl = computed(() => (family.value ? `${location.origin}/e/${family.value.elder_token}` : ''))
const steps = computed(() => t('family.howto').split(/\s*\d\.\s+/).filter(Boolean))
const relatives = computed(() => [...(family.value?.relatives ?? [])].sort((a, b) => a.notify_order - b.notify_order))
const rel = (r: string) => (te(`relation.${r}`) ? t(`relation.${r}`) : te(`link.roles.${r}`) ? t(`link.roles.${r}`) : r)

// новая ссылка экрана пожилого (телефон потерян): старая перестаёт работать сразу
const rotating = ref(false)
const rotated = ref(false)
const rotateError = ref<string | null>(null)
async function rotate() {
  if (rotating.value || !(await confirmDialog(t('family.rotate_confirm')))) return
  rotating.value = true
  rotateError.value = null
  try {
    const f = await api.rotateElderLink()
    session.family = f
    rotated.value = true
    haptic.success()
  } catch (e) {
    haptic.error()
    rotateError.value = e instanceof ApiError && e.status === 0 ? t('error.network') : t('error.save')
  } finally {
    rotating.value = false
  }
}

async function invite() {
  if (!family.value) return
  const r = await shareOrCopy(inviteLink(family.value.code), t('more.invite_text'))
  if (r === 'copied') {
    invited.value = true
    haptic.success()
    setTimeout(() => (invited.value = false), 2000)
  }
}

const zones = computed(() => {
  const list: string[] = (Intl as unknown as { supportedValuesOf?: (k: string) => string[] }).supportedValuesOf?.('timeZone') ?? ['Asia/Almaty', 'Asia/Aqtobe', 'Asia/Aqtau', 'Asia/Oral', 'Asia/Qyzylorda', 'Europe/Istanbul', 'Europe/Moscow', 'UTC']
  return list.includes(form.tz) ? list : [form.tz, ...list]
})

// данные семьи (GDPR): выгрузка JSON, выход из семьи, удаление семьи
const busy = ref<'export' | 'leave' | 'delete' | 'logout' | null>(null)
const dataError = ref<string | null>(null)
const exported = ref(false)
const netOr = (e: unknown, fallback: string) => (e instanceof ApiError && e.status === 0 ? t('error.network') : fallback)

async function exportData() {
  if (busy.value) return
  busy.value = 'export'
  dataError.value = null
  try {
    const data = await api.exportFamily()
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = `umutpa-family-${new Date().toISOString().slice(0, 10)}.json`
    document.body.append(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(a.href), 1000)
    exported.value = true
    haptic.success()
    setTimeout(() => (exported.value = false), 2500)
  } catch (e) {
    haptic.error()
    dataError.value = netOr(e, t('family.export_error'))
  } finally {
    busy.value = null
  }
}

async function leave() {
  if (busy.value) return
  if ((family.value?.relatives.length ?? 0) <= 1) { dataError.value = t('family.leave_last'); return }
  if (!(await confirmDialog(t('family.leave_confirm')))) return
  busy.value = 'leave'
  dataError.value = null
  try {
    await api.leaveFamily()
    session.logout()
    router.replace('/login')
  } catch (e) {
    haptic.error()
    dataError.value = e instanceof ApiError && e.status === 409 ? t('family.leave_last') : netOr(e, t('error.save'))
  } finally {
    busy.value = null
  }
}

async function removeFamily() {
  if (busy.value || !(await confirmDialog(t('family.delete_confirm', { name: family.value?.elder_name ?? '' })))) return
  busy.value = 'delete'
  dataError.value = null
  try {
    await api.deleteFamily()
    session.logout()
    router.replace('/')
  } catch (e) {
    haptic.error()
    dataError.value = netOr(e, t('error.save'))
  } finally {
    busy.value = null
  }
}

// В Telegram Mini App входит сам по initData, поэтому «Выйти» там отвязывает Telegram от участника:
// иначе следующий запуск снова откроет кабинет. Участник остаётся в семье, вернуться можно по коду.
async function logout() {
  if (busy.value) return
  if (!(await confirmDialog(t(inTelegram ? 'more.logout_confirm_tg' : 'more.logout_confirm')))) return
  if (inTelegram) {
    busy.value = 'logout'
    dataError.value = null
    try {
      await api.logoutTelegram()
    } catch (e) {
      haptic.error()
      dataError.value = netOr(e, t('error.save'))
      return
    } finally {
      busy.value = null
    }
    haptic.success()
  }
  session.logout()
  router.replace(inTelegram ? '/app/link' : '/login')
}

const usesTg = useMainButton({
  text: computed(() => (saved.value && !dirty.value ? t('common.saved') : t('common.save'))),
  onClick: save, loading: saving, disabled: computed(() => !dirty.value || !!phoneError.value || !!emailError.value || !!elderEmailError.value),
})
const inputCls = 'h-14 w-full rounded-full border-[1.5px] border-transparent bg-surface-2 px-5 text-ink placeholder:text-muted field-focus focus:outline-none focus-visible:border-indigo'
const selectCls = 'h-12 rounded-full border-[1.5px] border-transparent bg-surface-2 pl-4 pr-3 text-ink field-focus focus:outline-none focus-visible:border-indigo'
</script>

<template>
  <div class="mx-auto max-w-2xl px-5 pt-6 lg:mx-0 lg:max-w-none lg:px-0 lg:pt-0">
    <BackHeader :title="t('nav.family')" fallback="/app" />

    <div v-if="loadError" class="rounded-card bg-surface shadow-soft p-5">
      <ErrorText :text="loadError" />
      <Button class="mt-4" variant="secondary" @click="load">{{ t('common.retry') }}</Button>
    </div>
    <Skeleton v-else-if="!family" :rows="4" h="h-40" />

    <div v-else class="stagger space-y-4">
      <!-- врач и волонтёры -->
      <nav class="grid grid-cols-2 gap-3 lg:hidden">
        <RouterLink to="/app/care" class="press card-link flex items-center gap-3 rounded-card bg-indigo-soft p-4 font-semibold text-primary"><Stethoscope class="size-5 shrink-0" aria-hidden="true" /> {{ t('care.nav') }}</RouterLink>
        <RouterLink to="/app/volunteers" class="press card-link flex items-center gap-3 rounded-card bg-lime p-4 font-semibold text-lime-ink"><HandHeart class="size-5 shrink-0" aria-hidden="true" /> {{ t('vol.nav') }}</RouterLink>
      </nav>
      <!-- близкий -->
      <section class="rounded-card bg-surface shadow-soft p-5">
        <div class="mb-4 flex items-center gap-3">
          <img v-if="family.elder_photo_url" :src="family.elder_photo_url" alt="" width="56" height="56" class="size-14 rounded-full object-cover" />
          <h2 class="text-h2">{{ t('family.elder') }}</h2>
        </div>
        <label for="f-name" class="block text-small font-semibold">{{ t('family.name') }}</label>
        <input id="f-name" v-model="form.elder_name" type="text" autocomplete="off" class="mt-2" :class="inputCls" />

        <fieldset class="mt-5">
          <legend class="mb-2 text-small font-semibold">{{ t('family.lang') }}</legend>
          <div class="flex flex-wrap gap-2">
            <Chip v-for="l in LANGS" :key="l.v" :lang="l.v" :active="form.language === l.v" @click="form.language = l.v">{{ l.label }}</Chip>
          </div>
        </fieldset>

        <label for="f-notes" class="mt-5 block text-small font-semibold">{{ t('family.notes') }}</label>
        <textarea id="f-notes" v-model="form.notes" rows="3" class="mt-2 min-h-24 w-full resize-y rounded-tile border-[1.5px] border-transparent bg-surface-2 px-5 py-4 text-ink field-focus focus:outline-none focus-visible:border-indigo" />
        <div class="mt-3 flex flex-wrap gap-2">
          <Chip v-for="x in examples" :key="x" tone="soft" @click="addNote(x)">+ {{ x }}</Chip>
        </div>

        <label for="f-elder-email" class="mt-5 block text-small font-semibold">{{ t('family.elder_email', { name: form.elder_name || family.elder_name }) }}</label>
        <p class="mt-1 text-small text-muted">{{ t('family.elder_email_hint') }}</p>
        <input
          id="f-elder-email" v-model="form.elder_email" type="email" inputmode="email" autocomplete="off" placeholder="saule.apa@gmail.com"
          class="mt-2" :class="[inputCls, elderEmailError && 'border-coral-strong']"
          :aria-invalid="!!elderEmailError" aria-describedby="f-elder-email-err"
        />
        <p v-if="elderEmailError" id="f-elder-email-err" class="mt-2 text-small font-medium text-coral-ink">{{ elderEmailError }}</p>
        <p v-else-if="family.elder_email && form.elder_email.trim() === family.elder_email" class="mt-2 text-small text-muted">{{ t('family.elder_email_sent') }}</p>
      </section>

      <!-- голос озвучки -->
      <section v-if="voices.length" class="rounded-card bg-surface shadow-soft p-5">
        <h2 class="text-h2">{{ t('family.voice') }}</h2>
        <p class="mt-1 mb-4 text-small text-muted">{{ t('family.voice_hint') }}</p>
        <VoicePicker :voices="voices" :model-value="voice" :elder-name="family.elder_name" :lang="family.language" :saving="voiceSaving" @update:model-value="setVoice" />
        <p v-if="voiceNote" role="status" class="mt-3 flex items-center gap-2 text-small font-medium" :class="voiceNote === t('family.voice_saved') ? 'text-lime-ink' : 'text-coral-ink'">
          <Check v-if="voiceNote === t('family.voice_saved')" class="size-4" aria-hidden="true" /> {{ voiceNote }}
        </p>
      </section>

      <!-- телефон близкого -->
      <section class="rounded-card bg-surface shadow-soft p-5">
        <h2 class="mb-4 text-h2">{{ t('family.phone_link') }}</h2>
        <ElderPhoneLink :url="elderUrl" />
        <ol class="mt-5 space-y-3">
          <li v-for="(s, i) in steps" :key="i" class="flex items-start gap-3 text-body">
            <span class="tabular grid size-8 shrink-0 place-items-center rounded-full bg-indigo-soft text-small font-bold text-ink">{{ i + 1 }}</span>
            <span class="pt-1">{{ s }}</span>
          </li>
        </ol>
        <div class="mt-5 rounded-tile bg-surface-2 p-4">
          <p class="text-small text-muted">{{ t('family.rotate_hint') }}</p>
          <Button class="mt-3" variant="ghost" size="sm" :loading="rotating" @click="rotate">
            <RefreshCw v-if="!rotating" class="size-5" /> {{ t('family.rotate') }}
          </Button>
          <p v-if="rotated" role="status" class="mt-2 flex items-center gap-2 text-small font-medium text-lime-ink"><Check class="size-4" aria-hidden="true" /> {{ t('family.rotated') }}</p>
          <ErrorText :text="rotateError" />
        </div>
      </section>

      <!-- календарь -->
      <section v-if="calUrl" class="rounded-card bg-surface shadow-soft p-5">
        <h2 class="text-h2">{{ t('cal.title') }}</h2>
        <p class="mt-1 text-small text-muted">{{ t('cal.sub', { name: family.elder_name }) }}</p>
        <div class="mt-4 grid gap-3 sm:grid-cols-2">
          <a :href="googleCal" target="_blank" rel="noopener" class="press inline-flex min-h-12 items-center justify-center gap-2 rounded-full bg-primary px-5 text-body font-semibold text-on-primary">
            <CalendarPlus class="size-5" aria-hidden="true" /> {{ t('cal.google') }}
          </a>
          <a :href="webcal" class="press inline-flex min-h-12 items-center justify-center gap-2 rounded-full bg-surface-2 px-5 text-body font-semibold text-ink">
            <CalendarPlus class="size-5" aria-hidden="true" /> {{ t('cal.apple') }}
          </a>
        </div>
        <Button class="mt-3" variant="ghost" size="sm" @click="copyCal">
          <Check v-if="calCopied" class="size-5" /><Copy v-else class="size-5" /> {{ calCopied ? t('common.copied') : t('cal.copy') }}
        </Button>
      </section>

      <!-- родственники -->
      <section class="rounded-card bg-surface shadow-soft p-5">
        <h2 class="text-h2">{{ t('family.relatives') }}</h2>
        <p class="mt-1 text-small text-muted">{{ t('family.order') }}. {{ t('more.order_hint') }}</p>
        <ol class="mt-4 divide-y divide-line">
          <li v-for="r in relatives" :key="r.id" class="flex items-center gap-3 py-3">
            <span class="tabular grid size-10 shrink-0 place-items-center rounded-full bg-primary text-body font-bold text-on-primary" :aria-label="`${t('family.order')}: ${r.notify_order}`">{{ r.notify_order }}</span>
            <div class="min-w-0 flex-1">
              <p class="truncate text-body font-semibold">{{ r.name }}<span v-if="r.id === family.me.id" class="font-normal text-muted"> · {{ t('more.you') }}</span></p>
              <div class="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1">
                <span class="text-small text-muted">{{ rel(r.relation) }}</span>
                <span v-if="r.telegram_linked" class="inline-flex h-7 items-center gap-1 rounded-full bg-lime px-2.5 text-caption font-semibold text-ink">
                  <Check class="size-4" :stroke-width="2.5" aria-hidden="true" /> {{ t('family.tg_on') }}
                </span>
                <span v-else-if="r.email" class="inline-flex h-7 items-center gap-1 rounded-full bg-indigo-soft px-2.5 text-caption font-semibold text-ink">
                  <Mail class="size-4" aria-hidden="true" /> {{ t('auth.email') }}
                </span>
                <span v-else class="inline-flex h-7 items-center gap-1 rounded-full bg-surface-2 px-2.5 text-caption font-semibold text-ink">
                  <Send class="size-4" aria-hidden="true" /> {{ t('more.no_tg') }}
                </span>
              </div>
            </div>
          </li>
        </ol>
        <Button class="mt-3" variant="secondary" block @click="invite">
          <Check v-if="invited" class="size-5" /><UserPlus v-else class="size-5" />
          {{ invited ? t('common.copied') : t('action.invite') }}
        </Button>
        <p class="mt-2 text-caption text-muted">{{ t('more.invite_hint') }} · {{ t('login.code') }}: <span class="tabular font-mono font-semibold text-ink">{{ family.code }}</span></p>
      </section>

      <!-- мой телефон: для кнопки «Позвонить» на экране пожилого -->
      <section class="rounded-card bg-surface shadow-soft p-5">
        <label for="f-phone" class="block text-h3">{{ t('family.my_phone') }}</label>
        <p class="mt-1 text-small text-muted">{{ t('family.my_phone_hint', { name: family.elder_name }) }}</p>
        <input
          id="f-phone" v-model="form.phone" type="tel" inputmode="tel" autocomplete="tel" placeholder="+7 700 123 45 67"
          class="tabular mt-3" :class="[inputCls, phoneError && 'border-coral-strong']"
          :aria-invalid="!!phoneError" aria-describedby="f-phone-err"
        />
        <p v-if="phoneError" id="f-phone-err" class="mt-2 text-small font-medium text-coral-ink">{{ phoneError }}</p>
      </section>

      <!-- моя почта: вход без кода и письма вместо Telegram -->
      <section class="rounded-card bg-surface shadow-soft p-5">
        <label for="f-email" class="block text-h3">{{ t('family.email') }}</label>
        <p class="mt-1 text-small text-muted">{{ t('family.email_hint') }}</p>
        <input
          id="f-email" v-model="form.email" type="email" inputmode="email" autocomplete="email" placeholder="name@mail.kz"
          class="mt-3" :class="[inputCls, emailError && 'border-coral-strong']"
          :aria-invalid="!!emailError" aria-describedby="f-email-err"
        />
        <p v-if="emailError" id="f-email-err" class="mt-2 text-small font-medium text-coral-ink">{{ emailError }}</p>
        <p v-else-if="!family.me.telegram_linked && !form.email.trim()" class="mt-3 rounded-tile bg-amber px-4 py-3 text-small text-amber-ink">{{ t('family.no_channel') }}</p>
      </section>

      <!-- язык интерфейса -->
      <section class="rounded-card bg-surface shadow-soft p-5">
        <h2 class="mb-3 text-h3">{{ t('family.ui_lang') }}</h2>
        <div class="flex flex-wrap gap-2">
          <Chip v-for="l in SITE_LANGS" :key="l.v" :lang="l.v" :active="locale === l.v" @click="setLang(l.v)">{{ l.name }}</Chip>
        </div>
      </section>

      <!-- дополнительно -->
      <section class="rounded-card bg-surface shadow-soft">
        <button type="button" class="press flex min-h-16 w-full items-center justify-between gap-3 px-5 text-left" :aria-expanded="advanced" aria-controls="advanced" @click="advanced = !advanced">
          <span class="text-h3">{{ t('family.advanced') }}</span>
          <ChevronDown class="size-6 transition-transform duration-200" :class="{ 'rotate-180': advanced }" aria-hidden="true" />
        </button>
        <div v-show="advanced" id="advanced" class="space-y-4 px-5 pb-5">
          <label class="flex min-h-12 flex-wrap items-center justify-between gap-2">
            <span class="text-body">{{ t('family.miss_med') }}</span>
            <select v-model.number="form.miss_minutes_urgent" :class="selectCls">
              <option v-for="m in MINUTES" :key="m" :value="m">{{ t('family.minutes', { n: m }) }}</option>
            </select>
          </label>
          <label class="flex min-h-12 flex-wrap items-center justify-between gap-2">
            <span class="text-body">{{ t('family.miss_other') }}</span>
            <select v-model.number="form.miss_minutes_normal" :class="selectCls">
              <option v-for="m in MINUTES" :key="m" :value="m">{{ t('family.minutes', { n: m }) }}</option>
            </select>
          </label>
          <label class="flex min-h-12 flex-wrap items-center justify-between gap-2">
            <span class="text-body">{{ t('family.offline_after') }}</span>
            <select v-model.number="form.offline_minutes" :class="selectCls">
              <option v-for="m in MINUTES" :key="m" :value="m">{{ t('family.minutes', { n: m }) }}</option>
            </select>
          </label>
          <label class="block">
            <span class="text-body">{{ t('family.tz') }}</span>
            <select v-model="form.tz" class="mt-2 w-full" :class="selectCls">
              <option v-for="z in zones" :key="z" :value="z">{{ z }}</option>
            </select>
          </label>
          <div class="border-t border-line pt-2">
            <Toggle v-model="form.demo_mode" :label="t('family.demo')" />
          </div>
        </div>
      </section>

      <div v-if="!usesTg && (dirty || saved)" class="z-10 pt-2" :class="{ 'sticky bottom-3': dirty }">
        <Button block :variant="saved && !dirty ? 'lime' : 'primary'" :loading="saving" class="shadow-float" @click="save">
          <Check v-if="saved && !dirty" class="size-5" />
          {{ saved && !dirty ? t('common.saved') : t('common.save') }}
        </Button>
      </div>
      <p v-else-if="saved && !dirty" role="status" class="flex items-center gap-2 text-body font-medium text-lime-ink"><Check class="size-5" /> {{ t('common.saved') }}</p>
      <ErrorText :text="saveError" />

      <!-- данные семьи (GDPR) -->
      <section class="rounded-card bg-surface shadow-soft p-5">
        <h2 class="text-h3">{{ t('family.data') }}</h2>
        <p class="mt-1 text-small text-muted">{{ t('family.data_hint') }}</p>
        <div class="mt-4 space-y-2">
          <Button variant="secondary" block :loading="busy === 'export'" @click="exportData">
            <template v-if="busy !== 'export'"><Check v-if="exported" class="size-5" /><Download v-else class="size-5" /></template>
            {{ exported ? t('family.export_done') : t('family.export') }}
          </Button>
          <Button variant="ghost" block :loading="busy === 'leave'" @click="leave">
            <UserMinus v-if="busy !== 'leave'" class="size-5" /> {{ t('family.leave') }}
          </Button>
          <Button variant="danger" block :loading="busy === 'delete'" @click="removeFamily">
            <Trash2 v-if="busy !== 'delete'" class="size-5" /> {{ t('family.delete') }}
          </Button>
        </div>
        <ErrorText :text="dataError" />
      </section>

      <Button variant="danger" block :loading="busy === 'logout'" @click="logout">
        <LogOut v-if="busy !== 'logout'" class="size-5" /> {{ inTelegram ? t('more.logout_tg') : t('family.logout') }}
      </Button>
    </div>
  </div>
</template>
