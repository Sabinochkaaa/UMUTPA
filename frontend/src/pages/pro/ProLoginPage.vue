<script setup lang="ts">
// Вход для сотрудников: логин и пароль от администратора или поликлиники; в Telegram — сразу по аккаунту.
import { onMounted, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { HandHeart, Stethoscope, Trophy } from 'lucide-vue-next'
import { ApiError } from '../../api'
import { errorCode } from '../../api/pro'
import { useProSession } from '../../stores/pro'
import { haptic, inTelegram } from '../../composables/useTelegram'
import Button from '../../components/ui/Button.vue'
import ErrorText from '../../components/ui/ErrorText.vue'
import LangSwitch from '../../components/auth/LangSwitch.vue'
import AuthShell from '../../components/auth/AuthShell.vue'
import { field, label } from '../../components/pro/ui'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const s = useProSession()
const login = ref('')
const password = ref('')
const loading = ref(false)
const error = ref<string | null>(null)
const checking = ref(inTelegram)

function go() {
  const next = typeof route.query.next === 'string' && route.query.next.startsWith('/pro') ? route.query.next : s.home()
  router.replace(next)
}

onMounted(async () => {
  if (await s.ensure().catch(() => false)) go()
  checking.value = false
})

async function submit() {
  if (loading.value) return
  error.value = null
  if (!login.value.trim() || !password.value) { error.value = t('more.required'); return }
  loading.value = true
  try {
    await s.login(login.value.trim().toLowerCase(), password.value)
    haptic.success()
    go()
  } catch (e) {
    haptic.error()
    const c = errorCode(e)
    error.value = c === 'staff_blocked' ? t('pro.blocked') : e instanceof ApiError && e.status === 401 ? t('pro.bad_credentials')
      : e instanceof ApiError && e.status === 429 ? t('pro.too_many') : t('error.network')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <AuthShell variant="pro">
    <div class="safe-t relative mx-auto flex w-full max-w-md flex-1 flex-col px-5 pt-8 pb-8 lg:flex-none">
      <div class="flex items-center justify-between">
        <RouterLink to="/" class="flex items-center gap-2 text-h3 font-bold"><img src="/app-icon-192.png" alt="" class="size-9 rounded-xl" /> Umutpa</RouterLink>
        <LangSwitch />
      </div>
      <div class="mx-rise mt-10 rounded-card bg-surface p-6 shadow-soft">
        <span class="mx-bounce grid size-12 place-items-center rounded-2xl bg-indigo-soft text-primary [--d:150ms]"><Stethoscope class="size-6" aria-hidden="true" /></span>
        <h1 class="mt-4 text-h1">{{ t('pro.login_title') }}</h1>
        <p class="mt-2 text-small text-muted">{{ t('pro.login_sub') }}</p>
        <p v-if="checking" class="mt-6 text-small text-muted">{{ t('common.loading') }}</p>
        <form v-else class="mt-6 space-y-4" @submit.prevent="submit">
          <div>
            <label :class="label" for="pro-login">{{ t('pro.login_label') }}</label>
            <input id="pro-login" v-model="login" :class="field" autocomplete="username" autocapitalize="none" spellcheck="false" />
          </div>
          <div>
            <label :class="label" for="pro-pass">{{ t('pro.password_label') }}</label>
            <input id="pro-pass" v-model="password" :class="field" type="password" autocomplete="current-password" />
          </div>
          <ErrorText :text="error" />
          <Button type="submit" block :loading="loading">{{ t('pro.sign_in') }}</Button>
        </form>
      </div>
      <RouterLink to="/pro/volunteer/signup" class="press card-link mx-rise mt-4 flex items-center gap-3 rounded-card bg-lime p-5 text-ink [--d:120ms]">
        <HandHeart class="size-6 shrink-0 text-lime-ink" aria-hidden="true" />
        <span class="min-w-0">
          <span class="block font-semibold">{{ t('pro.be_volunteer') }}</span>
          <span class="block text-small text-muted">{{ t('pro.be_volunteer_sub') }}</span>
        </span>
      </RouterLink>
      <RouterLink to="/rating" class="press mx-rise mt-3 flex items-center justify-center gap-2 text-small font-semibold text-primary hover:underline [--d:180ms]"><Trophy class="size-4" aria-hidden="true" /> {{ t('rating.link') }}</RouterLink>
      <RouterLink to="/login" class="mx-rise mt-6 text-center text-small font-semibold text-primary hover:underline [--d:220ms]">{{ t('pro.family_login') }}</RouterLink>
    </div>
  </AuthShell>
</template>
