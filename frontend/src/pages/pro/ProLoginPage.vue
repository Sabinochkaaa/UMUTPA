<script setup lang="ts">
// Вход для сотрудников: логин и пароль от администратора или поликлиники; в Telegram — сразу по аккаунту.
import { onMounted, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ArrowRight } from 'lucide-vue-next'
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
        <RouterLink to="/" class="font-serif text-[1.5rem] leading-none font-semibold tracking-[-0.02em] lg:invisible">Umutpa</RouterLink>
        <LangSwitch />
      </div>
      <div class="mx-rise relative mt-12 rounded-card border border-line bg-surface px-6 pt-8 pb-6 sm:px-8">
        <span class="paper-tape" aria-hidden="true" />
        <h1 class="text-[2rem] leading-[1.15]">{{ t('pro.login_title') }}</h1>
        <p class="mt-3 text-body text-muted">{{ t('pro.login_sub') }}</p>
        <p v-if="checking" class="mt-6 text-small text-muted">{{ t('common.loading') }}</p>
        <form v-else class="mt-7 space-y-4" @submit.prevent="submit">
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
      <RouterLink to="/pro/volunteer/signup" class="press card-link group mx-rise mt-5 flex items-center gap-4 rounded-card border border-line bg-lime px-6 py-5 text-ink [--d:120ms]">
        <span class="min-w-0 flex-1">
          <span class="block font-serif text-[1.25rem] font-semibold">{{ t('pro.be_volunteer') }}</span>
          <span class="mt-1 block text-small text-muted">{{ t('pro.be_volunteer_sub') }}</span>
        </span>
        <ArrowRight class="chev-nudge size-5 shrink-0 text-lime-ink" aria-hidden="true" />
      </RouterLink>
      <div class="mx-rise mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-5 text-small font-semibold [--d:200ms]">
        <RouterLink to="/rating" class="underline decoration-line underline-offset-4 hover:decoration-ink">{{ t('rating.link') }}</RouterLink>
        <RouterLink to="/login" class="underline decoration-line underline-offset-4 hover:decoration-ink">{{ t('pro.family_login') }}</RouterLink>
      </div>
    </div>
  </AuthShell>
</template>
