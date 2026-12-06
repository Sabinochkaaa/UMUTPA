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
  <div class="app-h bg-canvas">
    <OfflineBar />
    <header class="sticky top-0 z-30 border-b border-line/70 bg-surface/90 backdrop-blur-xl">
      <div class="mx-auto flex h-16 max-w-6xl items-center gap-3 px-4">
        <RouterLink :to="s.home()" class="flex shrink-0 items-center gap-2 text-h3 font-bold">
          <img src="/app-icon-192.png" alt="" class="size-8 rounded-xl" />
          <span class="hidden sm:inline">Umutpa</span>
          <span class="rounded-full bg-indigo-soft px-2.5 py-0.5 text-caption font-semibold text-primary">{{ s.me ? t(`pro.role.${s.me.role}`) : '' }}</span>
        </RouterLink>
        <nav class="no-scrollbar hidden min-w-0 flex-1 gap-1 overflow-x-auto md:flex" :aria-label="t('pro.menu')">
          <RouterLink
            v-for="tab in tabs" :key="tab.to" :to="tab.to"
            class="press flex h-10 shrink-0 items-center gap-2 rounded-full px-3.5 text-small font-semibold transition-colors duration-200 ease-soft"
            :class="active(tab.to) ? 'nav-pill bg-primary text-on-primary shadow-[0_8px_18px_-10px_rgb(91_95_239/0.8)]' : 'text-muted hover:bg-surface-2 hover:text-ink'"
            :aria-current="active(tab.to) ? 'page' : undefined"
          >
            <component :is="tab.icon" class="size-4.5" aria-hidden="true" /> {{ t(tab.key) }}
          </RouterLink>
        </nav>
        <div class="flex-1 md:hidden" />
        <LangSwitch compact class="shrink-0" />
        <div class="hidden min-w-0 text-right md:block">
          <p class="truncate text-small font-semibold">{{ s.me?.name }}</p>
          <p class="truncate text-caption text-muted">{{ s.me?.clinic_name ?? '' }}</p>
        </div>
        <button v-if="s.me?.login" type="button" class="press grid size-10 shrink-0 place-items-center rounded-full text-muted transition-colors hover:bg-surface-2 hover:text-ink" :aria-label="t('pro.pw_change')" :title="t('pro.pw_change')" @click="openPw">
          <KeyRound class="size-5" aria-hidden="true" />
        </button>
        <button type="button" class="press grid size-10 shrink-0 place-items-center rounded-full text-muted transition-colors hover:bg-surface-2 hover:text-ink" :aria-label="t('pro.logout')" :title="t('pro.logout')" @click="logout">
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
    <nav v-if="tabs.length > 1" class="safe-b fixed inset-x-0 bottom-0 z-30 border-t border-line/70 bg-surface/95 backdrop-blur-xl md:hidden" :aria-label="t('pro.menu')">
      <div class="mx-auto flex max-w-md">
        <RouterLink
          v-for="tab in tabs" :key="tab.to" :to="tab.to"
          class="press flex min-h-16 flex-1 flex-col items-center justify-center gap-1 text-caption font-semibold transition-colors duration-200 ease-soft"
          :class="active(tab.to) ? 'text-primary' : 'text-muted'"
          :aria-current="active(tab.to) ? 'page' : undefined"
        >
          <span class="grid h-8 w-14 place-items-center rounded-full transition-colors duration-300 ease-soft" :class="active(tab.to) ? 'nav-pill bg-indigo-soft' : ''"><component :is="tab.icon" class="size-5" aria-hidden="true" /></span>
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
