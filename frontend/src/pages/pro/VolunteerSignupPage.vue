<script setup lang="ts">
// Регистрация волонтёра: профиль + поликлиника, которая его проверит. До проверки — только список просьб.
import { computed, onMounted, reactive, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ArrowLeft, ShieldCheck } from 'lucide-vue-next'
import { pro, errorCode, type ClinicBrief } from '../../api/pro'
import { useProSession } from '../../stores/pro'
import { haptic, tg } from '../../composables/useTelegram'
import Button from '../../components/ui/Button.vue'
import ErrorText from '../../components/ui/ErrorText.vue'
import { area, field, label } from '../../components/pro/ui'

const { t } = useI18n()
const router = useRouter()
const s = useProSession()
const clinics = ref<ClinicBrief[]>([])
const form = reactive({ name: '', login: '', password: '', phone: '', district: '', clinic_id: 0, about: '', consent: false })
const loading = ref(false)
const error = ref<string | null>(null)
onMounted(async () => {
  clinics.value = (await pro.publicClinics().catch(() => ({ clinics: [] }))).clinics
  if (clinics.value.length === 1) form.clinic_id = clinics.value[0].id
})
const ready = computed(() => form.name && form.login.length >= 3 && form.password.length >= 8 && form.phone && form.district && form.clinic_id && form.consent)

async function submit() {
  error.value = null
  if (!ready.value) { error.value = t('pro.fill_all'); haptic.error(); return }
  loading.value = true
  try {
    const r = await pro.signup({ ...form, login: form.login.trim().toLowerCase(), init_data: tg?.initData || undefined })
    s.signedIn(r.token, r.staff)
    haptic.success()
    router.replace('/pro/volunteer')
  } catch (e) {
    haptic.error()
    const c = errorCode(e)
    error.value = c === 'login_taken' ? t('pro.login_taken') : c === 'validation_error' ? t('pro.check_fields') : t('error.network')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="app-h relative overflow-x-hidden bg-canvas">
    <div class="blob-bg pointer-events-none absolute inset-x-0 top-0 h-64 opacity-70" aria-hidden="true" />
    <div class="safe-t relative mx-auto w-full max-w-md px-5 pt-6 pb-10">
      <RouterLink to="/pro/login" class="press inline-flex items-center gap-2 text-small font-semibold text-muted"><ArrowLeft class="size-4" aria-hidden="true" /> {{ t('common.back') }}</RouterLink>
      <h1 class="mx-rise mt-4 text-h1">{{ t('pro.signup_title') }}</h1>
      <p class="mt-2 text-small text-muted">{{ t('pro.signup_sub') }}</p>
      <div class="mx-rise mt-4 flex gap-3 rounded-card bg-indigo-soft p-4 text-small [--d:80ms]">
        <ShieldCheck class="size-5 shrink-0 text-primary" aria-hidden="true" />
        <p>{{ t('pro.signup_safety') }}</p>
      </div>
      <form class="mx-rise mt-6 space-y-4 rounded-card bg-surface p-5 shadow-soft [--d:140ms]" @submit.prevent="submit">
        <div><label :class="label" for="v-name">{{ t('pro.full_name') }}</label><input id="v-name" v-model="form.name" :class="field" autocomplete="name" maxlength="80" /></div>
        <div><label :class="label" for="v-phone">{{ t('pro.phone') }}</label><input id="v-phone" v-model="form.phone" :class="field" type="tel" placeholder="+7 7xx xxx xx xx" maxlength="20" /></div>
        <div><label :class="label" for="v-district">{{ t('pro.district') }}</label><input id="v-district" v-model="form.district" :class="field" :placeholder="t('pro.district_ph')" maxlength="80" /></div>
        <div>
          <label :class="label" for="v-clinic">{{ t('pro.clinic_check') }}</label>
          <select id="v-clinic" v-model.number="form.clinic_id" :class="field">
            <option :value="0" disabled>{{ t('pro.choose') }}</option>
            <option v-for="c in clinics" :key="c.id" :value="c.id">{{ c.name }}{{ c.district ? ` · ${c.district}` : '' }}</option>
          </select>
        </div>
        <div><label :class="label" for="v-about">{{ t('pro.about_you') }}</label><textarea id="v-about" v-model="form.about" :class="area" maxlength="300" :placeholder="t('pro.about_ph')" /></div>
        <div><label :class="label" for="v-login">{{ t('pro.login_label') }}</label><input id="v-login" v-model="form.login" :class="field" autocapitalize="none" spellcheck="false" autocomplete="username" placeholder="dana.k" maxlength="60" /></div>
        <div><label :class="label" for="v-pass">{{ t('pro.password_label') }}</label><input id="v-pass" v-model="form.password" :class="field" type="password" autocomplete="new-password" :placeholder="t('pro.password_min')" /></div>
        <label class="flex items-start gap-3 text-small">
          <input v-model="form.consent" type="checkbox" class="mt-1 size-5 accent-[var(--color-primary)]" />
          <span>{{ t('pro.volunteer_rules') }}</span>
        </label>
        <ErrorText :text="error" />
        <Button type="submit" block :loading="loading" :disabled="!ready">{{ t('pro.signup_submit') }}</Button>
      </form>
    </div>
  </div>
</template>
