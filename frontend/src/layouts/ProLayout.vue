<script setup lang="ts">
// Кабинет сотрудников: админ, поликлиника, врач, волонтёр. Меню зависит от роли.
import { computed, ref } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ChartPie, HandHeart, KeyRound, LogOut, Stethoscope, Users } from 'lucide-vue-next'
import { useProSession } from '../stores/pro'
import OfflineBar from '../components/ui/OfflineBar.vue'
import LangSwitch from '../components/auth/LangSwitch.vue'
import Sheet from '../components/ui/Sheet.vue'
import Button from '../components/ui/Button.vue'
import ErrorText from '../components/ui/ErrorText.vue'
import { field, label } from '../components/pro/ui'
import { pro } from '../api/pro'
import { ApiError } from '../api'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const s = useProSession()

const tabs = computed(() => {
  const role = s.me?.role
  const out: { to: string; key: string; icon: unknown }[] = []
  if (role === 'admin') out.push({ to: '/pro/admin', key: 'pro.nav_admin', icon: ChartPie })
  if (role === 'admin' || role === 'clinic' || role === 'doctor') out.push({ to: '/pro/patients', key: 'pro.nav_patients', icon: Stethoscope })
  if (role === 'admin' || role === 'clinic') out.push({ to: '/pro/team', key: 'pro.nav_team', icon: Users })
  if (role === 'volunteer') out.push({ to: '/pro/volunteer', key: 'pro.nav_volunteer', icon: HandHeart })
  return out
})
const active = (to: string) => route.path.startsWith(to)
function logout() {
  s.logout()
  router.replace('/pro/login')
}

// смена пароля (у входа по Telegram пароля нет — пункт скрыт)
const pwOpen = ref(false)
const pw = ref({ old: '', next: '', again: '' })
const pwError = ref('')
const pwDone = ref(false)
const pwBusy = ref(false)
function openPw() {
  pw.value = { old: '', next: '', again: '' }
  pwError.value = ''
  pwDone.value = false
  pwOpen.value = true
}
async function savePw() {
  pwError.value = ''
  if (pw.value.next.length < 8) return void (pwError.value = t('pro.password_min'))
  if (pw.value.next !== pw.value.again) return void (pwError.value = t('pro.pw_mismatch'))
  pwBusy.value = true
  try {
    await pro.changePassword(pw.value.old, pw.value.next)
    pwDone.value = true
  } catch (e) {
    pwError.value = e instanceof ApiError && e.status === 401 ? t('pro.pw_old_wrong') : t('pro.pw_failed')
  } finally {
    pwBusy.value = false
  }
}
</script>

<template>
  <div class="app-h">
    <OfflineBar />
    <header class="sticky top-0 z-30 border-b border-line bg-canvas">
      <div class="mx-auto flex h-16 max-w-6xl items-center gap-2 px-4 sm:gap-4 md:h-[72px]">
        <RouterLink :to="s.home()" class="flex shrink-0 items-baseline gap-3">
          <span class="font-serif text-[1.5rem] leading-none font-semibold tracking-[-0.02em]">Umutpa</span>
          <span v-if="s.me" class="paper-stamp hidden text-lime-ink min-[420px]:inline-flex">{{ t(`pro.role.${s.me.role}`) }}</span>
        </RouterLink>
        <nav class="no-scrollbar ml-4 hidden h-full min-w-0 flex-1 items-stretch gap-6 overflow-x-auto md:flex" :aria-label="t('pro.menu')">
          <RouterLink
            v-for="tab in tabs" :key="tab.to" :to="tab.to"
            class="relative flex shrink-0 items-center text-body font-medium transition-colors duration-200 ease-soft"
            :class="active(tab.to) ? 'text-ink' : 'text-muted hover:text-ink'"
            :aria-current="active(tab.to) ? 'page' : undefined"
          >
            {{ t(tab.key) }}
            <span v-if="active(tab.to)" class="absolute inset-x-0 -bottom-px h-[3px] rounded-t-sm bg-primary" aria-hidden="true" />
          </RouterLink>
        </nav>
        <div class="flex-1 md:hidden" />
        <LangSwitch compact class="shrink-0" />
        <div class="hidden min-w-0 border-l border-line pl-4 text-right lg:block">
          <p class="truncate text-small font-semibold">{{ s.me?.name }}</p>
          <p class="truncate text-caption text-muted">{{ s.me?.clinic_name ?? '' }}</p>
        </div>
        <button v-if="s.me?.login" type="button" class="press grid size-10 shrink-0 place-items-center rounded-lg text-muted transition-colors hover:bg-surface-2 hover:text-ink" :aria-label="t('pro.pw_change')" :title="t('pro.pw_change')" @click="openPw">
          <KeyRound class="size-5" aria-hidden="true" />
        </button>
        <button type="button" class="press grid size-10 shrink-0 place-items-center rounded-lg text-muted transition-colors hover:bg-surface-2 hover:text-ink" :aria-label="t('pro.logout')" :title="t('pro.logout')" @click="logout">
          <LogOut class="size-5" aria-hidden="true" />
        </button>
      </div>
    </header>
    <main class="mx-auto w-full max-w-6xl px-4 pt-6 pb-28 md:pb-24">
      <RouterView v-slot="{ Component }">
        <div :key="route.path" class="page-in"><component :is="Component" /></div>
      </RouterView>
    </main>
    <!-- телефон: меню внизу, под большим пальцем -->
    <nav v-if="tabs.length > 1" class="safe-b fixed inset-x-0 bottom-0 z-30 border-t border-line bg-canvas md:hidden" :aria-label="t('pro.menu')">
      <div class="mx-auto flex max-w-md">
        <RouterLink
          v-for="tab in tabs" :key="tab.to" :to="tab.to"
          class="press relative flex min-h-16 flex-1 flex-col items-center justify-center gap-1 text-caption font-semibold transition-colors duration-200 ease-soft"
          :class="active(tab.to) ? 'text-ink' : 'text-muted'"
          :aria-current="active(tab.to) ? 'page' : undefined"
        >
          <span v-if="active(tab.to)" class="absolute inset-x-6 top-0 h-[3px] rounded-b-sm bg-primary" aria-hidden="true" />
          <component :is="tab.icon" class="size-5" aria-hidden="true" />
          {{ t(tab.key) }}
        </RouterLink>
      </div>
    </nav>
    <Sheet v-model="pwOpen" :title="t('pro.pw_change')">
      <p v-if="pwDone" class="py-4 text-body">{{ t('pro.pw_changed') }}</p>
      <form v-else class="space-y-4 pt-2" @submit.prevent="savePw">
        <div><label :class="label" for="pw-old">{{ t('pro.pw_old') }}</label><input id="pw-old" v-model="pw.old" type="password" autocomplete="current-password" required :class="field" /></div>
        <div><label :class="label" for="pw-new">{{ t('pro.pw_new') }}</label><input id="pw-new" v-model="pw.next" type="password" autocomplete="new-password" required minlength="8" :class="field" /></div>
        <div><label :class="label" for="pw-again">{{ t('pro.pw_again') }}</label><input id="pw-again" v-model="pw.again" type="password" autocomplete="new-password" required :class="field" /></div>
        <ErrorText :text="pwError" />
        <Button type="submit" block :loading="pwBusy">{{ t('common.save') }}</Button>
      </form>
    </Sheet>
  </div>
</template>
