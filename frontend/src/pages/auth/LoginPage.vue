<script setup lang="ts">
// 4.1 Вход по коду семьи (браузер). Мягкие пятна сверху (TYB), одна главная кнопка.
import { computed, ref } from 'vue'
import { useRoute, useRouter, RouterLink } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { Send } from 'lucide-vue-next'
import { useSession } from '../../stores/session'
import { ApiError, MOCK } from '../../api'
import { haptic, openTelegramBot } from '../../composables/useTelegram'
import Button from '../../components/ui/Button.vue'
import ErrorText from '../../components/ui/ErrorText.vue'
import CodeInput from '../../components/auth/CodeInput.vue'
import LangSwitch from '../../components/auth/LangSwitch.vue'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const session = useSession()

const code = ref(typeof route.query.code === 'string' ? route.query.code.toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 6) : '')
const loading = ref(false)
const error = ref<string | null>(null)
const ready = computed(() => code.value.length === 6)

async function submit() {
  if (!ready.value || loading.value) return
  loading.value = true
  error.value = null
  try {
    await session.loginCode(code.value)
    haptic.success()
    const next = typeof route.query.next === 'string' && route.query.next.startsWith('/app') ? route.query.next : '/app'
    router.replace(next)
  } catch (e) {
    haptic.error()
    error.value = e instanceof ApiError && e.status === 0 ? t('error.network') : e instanceof ApiError && e.status >= 500 ? t('error.network') : t('login.bad_code')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="app-h relative flex flex-col overflow-x-hidden bg-canvas">
    <div class="blob-bg pointer-events-none absolute inset-x-0 top-0 h-[55%] opacity-90" aria-hidden="true" />
    <div class="safe-t relative mx-auto flex w-full max-w-md flex-1 flex-col px-5 pt-8 pb-8">
      <div class="flex items-center gap-3">
        <img src="/app-icon-192.png" alt="" width="44" height="44" class="size-11 rounded-thumb" />
        <span class="text-h3">Umutpa</span>
      </div>

      <div class="mt-auto pt-16">
        <h1 class="text-h1">{{ t('login.title') }}</h1>
        <p class="mt-3 text-body text-muted">{{ t('login.subtitle') }}</p>
      </div>

      <form class="mt-8" novalidate @submit.prevent="submit">
        <CodeInput v-model="code" :label="t('login.code')" :invalid="!!error" @enter="submit" />
        <ErrorText :text="error" />
        <p v-if="MOCK" class="mt-2 text-caption text-muted">
          {{ t('more.demo_hint', { code: '7K2Q9M' }) }}
          <button v-if="code !== '7K2Q9M'" type="button" class="ml-1 min-h-8 font-semibold text-indigo underline underline-offset-2" @click="code = '7K2Q9M'">7K2Q9M</button>
        </p>
        <div class="mt-5 space-y-3">
          <Button type="submit" block :loading="loading" :disabled="!ready">{{ t('login.enter') }}</Button>
          <Button variant="secondary" block @click="openTelegramBot()"><Send class="size-5" /> {{ t('action.open_tg') }}</Button>
        </div>
      </form>

      <div class="mt-6 flex flex-wrap items-center justify-between gap-3">
        <RouterLink to="/new" class="press inline-flex min-h-12 items-center text-body font-semibold text-indigo">{{ t('login.new_family') }}</RouterLink>
        <LangSwitch />
      </div>
    </div>
  </div>
</template>
