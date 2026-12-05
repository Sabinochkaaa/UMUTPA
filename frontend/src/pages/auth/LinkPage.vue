<script setup lang="ts">
// 4.2 Привязка Telegram (только Mini App): один раз ввести код семьи.
import { computed, ref } from 'vue'
import { useRouter, RouterLink } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { useSession } from '../../stores/session'
import { ApiError } from '../../api'
import { haptic, tg, useMainButton } from '../../composables/useTelegram'
import Button from '../../components/ui/Button.vue'
import ErrorText from '../../components/ui/ErrorText.vue'
import CodeInput from '../../components/auth/CodeInput.vue'
import RolePicker from '../../components/auth/RolePicker.vue'

const { t } = useI18n()
const router = useRouter()
const session = useSession()

const name = tg?.initDataUnsafe.user?.first_name ?? ''
const photo = tg?.initDataUnsafe.user?.photo_url
const role = ref<string>('')
const code = ref('')
const loading = ref(false)
const error = ref<string | null>(null)
const ready = computed(() => code.value.length === 6 && !!role.value)

async function submit() {
  if (loading.value) return
  if (!ready.value) { error.value = t('more.required'); haptic.error(); return }
  loading.value = true
  error.value = null
  try {
    await session.linkTelegram(code.value, role.value)
    haptic.success()
    router.replace('/app')
  } catch (e) {
    haptic.error()
    error.value = e instanceof ApiError && (e.status === 0 || e.status >= 500) ? t('error.network') : t('login.bad_code')
  } finally {
    loading.value = false
  }
}

const usesTg = useMainButton({ text: computed(() => t('link.submit')), onClick: submit, loading, disabled: computed(() => !ready.value) })
</script>

<template>
  <div class="app-h relative overflow-x-hidden bg-canvas">
    <div class="blob-bg pointer-events-none absolute inset-x-0 top-0 h-64 opacity-70" aria-hidden="true" />
    <div class="safe-t relative mx-auto w-full max-w-md px-5 pt-10 pb-10">
      <img v-if="photo" :src="photo" alt="" width="64" height="64" class="mx-bounce mb-4 size-16 rounded-full shadow-soft" />
      <img v-else src="/icons/sun.webp" alt="" width="64" height="64" class="sun-float mb-4 size-16" />
      <h1 class="mx-rise text-h1 break-words">{{ t('link.hello', { name }) }}</h1>
      <p class="mx-rise mt-3 text-body text-muted [--d:60ms]">{{ t('link.text') }}</p>

      <form class="mx-rise mt-8 space-y-6 [--d:120ms]" novalidate @submit.prevent="submit">
        <div>
          <CodeInput v-model="code" :label="t('login.code')" :invalid="!!error && code.length !== 6" @enter="submit" />
        </div>
        <RolePicker v-model="role" :legend="t('link.who')" :invalid="!!error && !role" />
        <ErrorText :text="error" />
        <Button v-if="!usesTg" type="submit" block :loading="loading" :disabled="!ready">{{ t('link.submit') }}</Button>
      </form>

      <RouterLink to="/new" class="press mt-6 inline-flex min-h-12 items-center text-body font-semibold text-indigo">{{ t('login.new_family') }}</RouterLink>
    </div>
  </div>
</template>
