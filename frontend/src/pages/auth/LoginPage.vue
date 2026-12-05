<script setup lang="ts">
// 4.1 Вход (браузер): код семьи → «Кто вы?» (выбрать себя или новый участник) или вход по почте.
import { computed, ref } from 'vue'
import { useRoute, useRouter, RouterLink } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ArrowLeft, ChevronRight, Mail, Send, Stethoscope, UserPlus } from 'lucide-vue-next'
import { useSession } from '../../stores/session'
import { api, ApiError, MOCK } from '../../api'
import type { UiLang, WhoResult } from '../../api/types'
import { haptic, openTelegramBot } from '../../composables/useTelegram'
import Button from '../../components/ui/Button.vue'
import ErrorText from '../../components/ui/ErrorText.vue'
import CodeInput from '../../components/auth/CodeInput.vue'
import LangSwitch from '../../components/auth/LangSwitch.vue'
import RolePicker from '../../components/auth/RolePicker.vue'

const { t, te, locale } = useI18n()
const route = useRoute()
const router = useRouter()
const session = useSession()

type Step = 'code' | 'who' | 'new' | 'email'
const step = ref<Step>('code')
const code = ref(typeof route.query.code === 'string' ? route.query.code.toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 6) : '')
const loading = ref(false)
const error = ref<string | null>(null)
const ready = computed(() => code.value.length === 6)
const who = ref<WhoResult | null>(null)
const ticket = ref<string | null>(null)
const notice = ref<string | null>(null)

const rel = (r: string) => (te(`relation.${r}`) ? t(`relation.${r}`) : te(`link.roles.${r}`) ? t(`link.roles.${r}`) : r)
const initial = (n: string) => n.trim().charAt(0).toUpperCase()

function go(next: Step) {
  error.value = null
  step.value = next
  window.scrollTo({ top: 0 })
}

function done() {
  haptic.success()
  const next = typeof route.query.next === 'string' && route.query.next.startsWith('/app') ? route.query.next : '/app'
  router.replace(next)
}

function fail(e: unknown, fallback: string) {
  haptic.error()
  error.value = e instanceof ApiError && (e.status === 0 || e.status >= 500) ? t('error.network') : fallback
}

const extra = () => (ticket.value ? { email_ticket: ticket.value } : {})

async function submitCode() {
  if (!ready.value || loading.value) return
  loading.value = true
  error.value = null
  try {
    const r = await session.loginCode({ code: code.value, ...extra() })
    if (r) { who.value = r; go('who') } else done()
  } catch (e) {
    fail(e, t('login.bad_code'))
  } finally {
    loading.value = false
  }
}

async function pick(id: number) {
  if (loading.value) return
  loading.value = true
  try {
    await session.loginCode({ code: code.value, relative_id: id, ...extra() })
    done()
  } catch (e) {
    fail(e, t('error.save'))
  } finally {
    loading.value = false
  }
}

// новый участник
const myName = ref('')
const role = ref('')
const triedNew = ref(false)
async function join() {
  triedNew.value = true
  if (!myName.value.trim() || !role.value) { haptic.error(); return }
  if (loading.value) return
  loading.value = true
  try {
    await session.loginCode({ code: code.value, name: myName.value.trim(), relation: role.value,
      ui_language: locale.value as UiLang, ...extra() })
    done()
  } catch (e) {
    fail(e, t('error.save'))
  } finally {
    loading.value = false
  }
}

// вход по почте
const email = ref('')
const sentTo = ref<string | null>(null)
const emailCode = ref('')
const emailOk = computed(() => /^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/.test(email.value.trim()))
async function sendEmail() {
  if (loading.value) return
  if (!emailOk.value) { error.value = t('auth.email_invalid'); haptic.error(); return }
  loading.value = true
  error.value = null
  try {
    await api.emailStart(email.value.trim(), locale.value as UiLang)
    sentTo.value = email.value.trim()
    emailCode.value = ''
    haptic.success()
  } catch (e) {
    const off = e instanceof ApiError && (e.body as { error?: { code?: string } } | undefined)?.error?.code === 'email_not_configured'
    fail(e, t('error.network'))
    if (off) error.value = t('auth.email_off')
  } finally {
    loading.value = false
  }
}
async function verifyEmail() {
  if (!sentTo.value || emailCode.value.length !== 6 || loading.value) return
  loading.value = true
  error.value = null
  try {
    const tk = await session.loginEmail(sentTo.value, emailCode.value)
    if (tk === null) { done(); return }
    ticket.value = tk
    notice.value = t('auth.email_linked')
    go('code')
  } catch (e) {
    fail(e, t('auth.email_bad'))
  } finally {
    loading.value = false
  }
}
const onEmailCode = (e: Event) => {
  emailCode.value = (e.target as HTMLInputElement).value.replace(/\D/g, '').slice(0, 6)
  if (emailCode.value.length === 6) verifyEmail()
}
const field = 'h-14 w-full rounded-full border-[1.5px] bg-surface-2 px-5 text-ink placeholder:text-muted focus:outline-none focus-visible:border-indigo'
</script>

<template>
  <div class="app-h relative flex flex-col overflow-x-hidden bg-canvas">
    <div class="blob-bg pointer-events-none absolute inset-x-0 top-0 h-[55%] opacity-90" aria-hidden="true" />
    <div class="safe-t relative mx-auto flex w-full max-w-md flex-1 flex-col px-5 pt-8 pb-8">
      <div class="flex items-center justify-between gap-3">
        <div class="flex items-center gap-3">
          <img src="/app-icon-192.png" alt="" width="44" height="44" class="size-11 rounded-thumb" />
          <span class="text-h3">Umutpa</span>
        </div>
        <button v-if="step !== 'code'" type="button" class="press inline-flex min-h-12 items-center gap-1 text-body font-semibold text-indigo"
          @click="go(step === 'new' ? 'who' : 'code')">
          <ArrowLeft class="size-5" /> {{ t('auth.back') }}
        </button>
      </div>

      <!-- код семьи -->
      <template v-if="step === 'code'">
        <div class="mt-auto pt-16">
          <h1 class="text-h1">{{ t('login.title') }}</h1>
          <p class="mt-3 text-body text-muted">{{ t('login.subtitle') }}</p>
        </div>
        <p v-if="notice" class="mt-6 rounded-tile bg-surface p-4 text-small" role="status">{{ notice }}</p>
        <form class="mt-8" novalidate @submit.prevent="submitCode">
          <CodeInput v-model="code" :label="t('login.code')" :invalid="!!error" @enter="submitCode" />
          <ErrorText :text="error" />
          <p v-if="MOCK" class="mt-2 text-caption text-muted">
            {{ t('more.demo_hint', { code: '7K2Q9M' }) }}
            <button v-if="code !== '7K2Q9M'" type="button" class="ml-1 min-h-8 font-semibold text-indigo underline underline-offset-2" @click="code = '7K2Q9M'">7K2Q9M</button>
          </p>
          <div class="mt-5 space-y-3">
            <Button type="submit" block :loading="loading" :disabled="!ready">{{ t('login.enter') }}</Button>
            <Button v-if="!ticket" variant="secondary" block @click="go('email')"><Mail class="size-5" /> {{ t('auth.by_email') }}</Button>
            <Button v-if="!ticket" variant="secondary" block @click="openTelegramBot()"><Send class="size-5" /> {{ t('action.open_tg') }}</Button>
          </div>
        </form>
        <div class="mt-6 flex flex-wrap items-center justify-between gap-3">
          <RouterLink to="/new" class="press inline-flex min-h-12 items-center text-body font-semibold text-indigo">{{ t('login.new_family') }}</RouterLink>
          <LangSwitch />
        </div>
        <RouterLink to="/pro/login" class="press mt-2 inline-flex min-h-12 items-center gap-2 text-body font-semibold text-muted"><Stethoscope class="size-5" aria-hidden="true" /> {{ t('pro.staff_enter') }}</RouterLink>
      </template>

      <!-- кто вы -->
      <template v-else-if="step === 'who' && who">
        <div class="pt-12">
          <h1 class="text-h1">{{ t('auth.who_title') }}</h1>
          <p class="mt-3 text-body text-muted">{{ t('auth.who_sub', { name: who.elder_name }) }}</p>
        </div>
        <ul class="mt-8 space-y-3">
          <li v-for="r in who.relatives" :key="r.id">
            <button type="button" class="press flex min-h-16 w-full items-center gap-4 rounded-card bg-surface px-4 py-3 text-left disabled:opacity-60"
              :disabled="loading" @click="pick(r.id)">
              <span class="grid size-12 shrink-0 place-items-center rounded-full bg-primary text-h3 text-on-primary" aria-hidden="true">{{ initial(r.name) }}</span>
              <span class="min-w-0 flex-1">
                <span class="block truncate text-body font-semibold">{{ r.name }}</span>
                <span v-if="r.relation" class="block truncate text-small text-muted">{{ rel(r.relation) }}</span>
              </span>
              <ChevronRight class="size-5 shrink-0 text-muted" />
            </button>
          </li>
          <li>
            <button type="button" class="press flex min-h-16 w-full items-center gap-4 rounded-card border-[1.5px] border-dashed border-line px-4 py-3 text-left"
              @click="go('new')">
              <span class="grid size-12 shrink-0 place-items-center rounded-full bg-surface-2" aria-hidden="true"><UserPlus class="size-5" /></span>
              <span class="flex-1 text-body font-semibold">{{ t('auth.new_member') }}</span>
              <ChevronRight class="size-5 shrink-0 text-muted" />
            </button>
          </li>
        </ul>
        <ErrorText :text="error" />
      </template>

      <!-- новый участник -->
      <template v-else-if="step === 'new'">
        <div class="pt-12">
          <h1 class="text-h1">{{ t('auth.new_title') }}</h1>
          <p class="mt-3 text-body text-muted">{{ t('auth.new_sub') }}</p>
        </div>
        <form class="mt-8 space-y-6 rounded-card bg-surface p-5" novalidate @submit.prevent="join">
          <div>
            <label for="join-name" class="block text-body font-semibold">{{ t('new.your_name') }}</label>
            <input id="join-name" v-model="myName" type="text" maxlength="60" autocomplete="given-name" placeholder="Ерлан"
              class="mt-3" :class="[field, triedNew && !myName.trim() ? 'border-coral-ink' : 'border-transparent']" />
            <p v-if="triedNew && !myName.trim()" class="mt-2 text-small font-medium text-coral-ink">{{ t('more.required') }}</p>
          </div>
          <RolePicker v-model="role" :legend="t('new.role')" :invalid="triedNew" />
          <ErrorText :text="error" />
          <Button type="submit" block :loading="loading">{{ t('auth.join') }}</Button>
        </form>
      </template>

      <!-- почта -->
      <template v-else-if="step === 'email'">
        <div class="mt-auto pt-16">
          <h1 class="text-h1">{{ t('auth.email_title') }}</h1>
          <p class="mt-3 text-body text-muted">{{ t('auth.email_sub') }}</p>
        </div>
        <form class="mt-8 space-y-4" novalidate @submit.prevent="sentTo ? verifyEmail() : sendEmail()">
          <div>
            <label for="login-email" class="mb-2 block text-small font-semibold">{{ t('auth.email') }}</label>
            <input id="login-email" v-model="email" type="email" inputmode="email" autocomplete="email" placeholder="name@mail.kz"
              :class="[field, 'border-transparent']" :readonly="!!sentTo" @focus="sentTo = null" />
          </div>
          <template v-if="sentTo">
            <p class="text-small text-muted" role="status">{{ t('auth.email_sent', { email: sentTo }) }}</p>
            <div>
              <label for="login-email-code" class="mb-2 block text-small font-semibold">{{ t('auth.email_code') }}</label>
              <input id="login-email-code" :value="emailCode" type="text" inputmode="numeric" autocomplete="one-time-code" maxlength="6"
                placeholder="••••••" :class="[field, 'tabular text-center font-mono text-h3 tracking-[0.4em]', error ? 'border-coral-ink' : 'border-transparent']"
                @input="onEmailCode" />
            </div>
          </template>
          <ErrorText :text="error" />
          <Button type="submit" block :loading="loading" :disabled="sentTo ? emailCode.length !== 6 : !email.trim()">
            {{ sentTo ? t('auth.email_check') : t('auth.email_send') }}
          </Button>
          <button v-if="sentTo" type="button" class="press inline-flex min-h-12 items-center text-body font-semibold text-indigo" @click="sendEmail">
            {{ t('auth.email_resend') }}
          </button>
        </form>
        <button type="button" class="press mt-4 inline-flex min-h-12 items-center text-body font-semibold text-indigo" @click="go('code')">{{ t('auth.by_code') }}</button>
      </template>
    </div>
  </div>
</template>
