<script setup lang="ts">
// 4.3 Новая семья (P1): близкий, язык, ваше имя и роль → экран успеха с кодом, приглашением и ссылкой для телефона.
import { computed, ref } from 'vue'
import { useRouter, RouterLink } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { Check, Copy, UserPlus } from 'lucide-vue-next'
import { api, auth, ApiError } from '../../api'
import type { Lang, UiLang } from '../../api/types'
import { useSession } from '../../stores/session'
import { haptic, inviteLink, tg, useMainButton } from '../../composables/useTelegram'
import Button from '../../components/ui/Button.vue'
import Chip from '../../components/ui/Chip.vue'
import ErrorText from '../../components/ui/ErrorText.vue'
import SuccessScreen from '../../components/ui/SuccessScreen.vue'
import LangSwitch from '../../components/auth/LangSwitch.vue'
import ElderPhoneLink from '../../components/people/ElderPhoneLink.vue'
import { copyText, shareOrCopy } from '../../components/people/share'

const { t, locale } = useI18n()
const router = useRouter()
const session = useSession()

const langs: { v: Lang; label: string }[] = [
  { v: 'kk', label: 'Қазақша' }, { v: 'ru', label: 'Русский' }, { v: 'tr', label: 'Türkçe' }, { v: 'en', label: 'English' },
]
const roles = ['daughter', 'son', 'grandchild', 'other'] as const

const elderName = ref('')
const language = ref<Lang>((locale.value as UiLang) ?? 'kk')
const myName = ref(tg?.initDataUnsafe.user?.first_name ?? '')
const role = ref('')
const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || 'Asia/Almaty'

const loading = ref(false)
const error = ref<string | null>(null)
const tried = ref(false)
const ready = computed(() => !!elderName.value.trim() && !!myName.value.trim() && !!role.value)
const result = ref<{ code: string; elder_token: string } | null>(null)
const copied = ref<'code' | 'invite' | null>(null)

async function create() {
  tried.value = true
  if (!ready.value) { haptic.error(); return }
  if (loading.value) return
  loading.value = true
  error.value = null
  try {
    const r = await api.createFamily({
      elder_name: elderName.value.trim(), language: language.value, relative_name: myName.value.trim(), relation: role.value,
      tz, ui_language: locale.value as UiLang, init_data: tg?.initData || undefined,
    })
    auth.set(r.token)
    await session.loadFamily().catch(() => undefined)
    result.value = { code: r.code, elder_token: r.elder_token }
    haptic.success()
    window.scrollTo({ top: 0 })
  } catch (e) {
    haptic.error()
    error.value = e instanceof ApiError && e.status === 0 ? t('error.network') : t('error.save')
  } finally {
    loading.value = false
  }
}

const elderUrl = computed(() => (result.value ? `${location.origin}/e/${result.value.elder_token}` : ''))
async function copyCode() {
  if (result.value && (await copyText(result.value.code))) flash('code')
}
async function invite() {
  if (!result.value) return
  const r = await shareOrCopy(inviteLink(result.value.code), t('more.invite_text'))
  if (r === 'copied') flash('invite')
}
function flash(k: 'code' | 'invite') {
  copied.value = k
  haptic.success()
  setTimeout(() => (copied.value = null), 2000)
}
const goHome = () => router.replace('/app')

const usesTg = useMainButton({
  text: computed(() => (result.value ? t('action.go_home') : t('new.create'))),
  onClick: () => (result.value ? goHome() : create()),
  loading,
})
const fieldErr = (v: string) => tried.value && !v.trim()
</script>

<template>
  <div class="app-h relative overflow-x-hidden bg-canvas">
    <div class="safe-t relative mx-auto w-full max-w-xl px-5 pt-6 pb-10">
      <template v-if="!result">
        <div class="blob-bg pointer-events-none absolute inset-x-0 top-0 h-56 opacity-60" aria-hidden="true" />
        <div class="relative flex items-center justify-between gap-3">
          <RouterLink to="/login" class="flex items-center gap-2 text-h3">
            <img src="/app-icon-192.png" alt="" width="36" height="36" class="size-9 rounded-xl" /> Umutpa
          </RouterLink>
          <LangSwitch />
        </div>
        <h1 class="relative mt-10 text-display">{{ t('more.new_title') }}</h1>
        <p class="relative mt-2 text-body text-muted">{{ t('more.new_sub') }}</p>

        <form class="relative mt-8 space-y-6" novalidate @submit.prevent="create">
          <div class="rounded-card bg-surface p-5">
            <label for="elder-name" class="block text-body font-semibold">{{ t('new.elder_name') }}</label>
            <p id="elder-hint" class="mt-1 text-small text-muted">{{ t('new.elder_hint') }}</p>
            <input id="elder-name" v-model="elderName" type="text" autocomplete="off" placeholder="Сәуле апа" aria-describedby="elder-hint"
              class="mt-3 h-14 w-full rounded-full border-[1.5px] bg-surface-2 px-5 text-ink placeholder:text-muted focus:outline-none focus-visible:border-indigo"
              :class="fieldErr(elderName) ? 'border-coral-ink' : 'border-transparent'" />
            <p v-if="fieldErr(elderName)" class="mt-2 text-small font-medium text-coral-ink">{{ t('more.required') }}</p>

            <fieldset class="mt-6">
              <legend class="mb-2 text-body font-semibold">{{ t('new.lang') }}</legend>
              <div class="flex flex-wrap gap-2">
                <Chip v-for="l in langs" :key="l.v" :active="language === l.v" :lang="l.v" @click="language = l.v">{{ l.label }}</Chip>
              </div>
            </fieldset>
          </div>

          <div class="rounded-card bg-surface p-5">
            <label for="my-name" class="block text-body font-semibold">{{ t('new.your_name') }}</label>
            <input id="my-name" v-model="myName" type="text" autocomplete="given-name" placeholder="Айгүл"
              class="mt-3 h-14 w-full rounded-full border-[1.5px] bg-surface-2 px-5 text-ink placeholder:text-muted focus:outline-none focus-visible:border-indigo"
              :class="fieldErr(myName) ? 'border-coral-ink' : 'border-transparent'" />
            <p v-if="fieldErr(myName)" class="mt-2 text-small font-medium text-coral-ink">{{ t('more.required') }}</p>

            <fieldset class="mt-6">
              <legend class="mb-2 text-body font-semibold">{{ t('new.role') }}</legend>
              <div class="flex flex-wrap gap-2">
                <Chip v-for="r in roles" :key="r" :active="role === r" @click="role = r">{{ t(`link.roles.${r}`) }}</Chip>
              </div>
              <p v-if="tried && !role" class="mt-2 text-small font-medium text-coral-ink">{{ t('more.required') }}</p>
            </fieldset>
            <p class="mt-5 text-caption text-muted">{{ t('family.tz') }}: {{ tz }}</p>
          </div>

          <ErrorText :text="error" />
          <Button v-if="!usesTg" type="submit" block :loading="loading">{{ t('new.create') }}</Button>
        </form>
        <RouterLink to="/login" class="press mt-4 inline-flex min-h-12 items-center text-body font-semibold text-indigo">{{ t('more.have_code') }}</RouterLink>
      </template>

      <template v-else>
        <SuccessScreen :title="t('new.done')">
          <div class="rounded-tile bg-surface-2 p-4 text-left">
            <p class="text-small text-muted">{{ t('login.code') }}</p>
            <div class="mt-1 flex items-center justify-between gap-3">
              <span class="tabular font-mono text-h2 tracking-[0.25em]">{{ result.code }}</span>
              <Button variant="secondary" size="sm" @click="copyCode">
                <Check v-if="copied === 'code'" class="size-5" /><Copy v-else class="size-5" />
                {{ copied === 'code' ? t('common.copied') : t('common.copy') }}
              </Button>
            </div>
          </div>
          <Button variant="secondary" block @click="invite">
            <Check v-if="copied === 'invite'" class="size-5" /><UserPlus v-else class="size-5" />
            {{ copied === 'invite' ? t('common.copied') : t('new.invite') }}
          </Button>
        </SuccessScreen>

        <section class="mt-6 rounded-card bg-surface p-5">
          <h2 class="text-h3">{{ t('new.elder_link', { name: elderName }) }}</h2>
          <p class="mt-1 mb-4 text-small text-muted">{{ t('more.elder_link_hint') }}</p>
          <ElderPhoneLink :url="elderUrl" />
        </section>

        <Button v-if="!usesTg" class="mt-6" block @click="goHome">{{ t('action.go_home') }}</Button>
      </template>
    </div>
  </div>
</template>
