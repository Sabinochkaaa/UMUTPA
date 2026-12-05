<script setup lang="ts">
// Кабинет сотрудников: админ, поликлиника, врач, волонтёр. Меню зависит от роли.
import { computed } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ChartPie, HandHeart, LogOut, Stethoscope, Users } from 'lucide-vue-next'
import { useProSession } from '../stores/pro'
import OfflineBar from '../components/ui/OfflineBar.vue'
import { setUiLang } from '../i18n'

const { t, locale } = useI18n()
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
const toggleLang = () => setUiLang(locale.value === 'kk' ? 'ru' : 'kk')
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
        <nav class="no-scrollbar flex min-w-0 flex-1 gap-1 overflow-x-auto" :aria-label="t('pro.menu')">
          <RouterLink
            v-for="tab in tabs" :key="tab.to" :to="tab.to"
            class="press flex h-10 shrink-0 items-center gap-2 rounded-full px-3.5 text-small font-semibold"
            :class="active(tab.to) ? 'bg-primary text-on-primary' : 'text-muted hover:bg-surface-2 hover:text-ink'"
            :aria-current="active(tab.to) ? 'page' : undefined"
          >
            <component :is="tab.icon" class="size-4.5" aria-hidden="true" /> {{ t(tab.key) }}
          </RouterLink>
        </nav>
        <button type="button" class="press h-10 shrink-0 rounded-full px-3 text-small font-semibold text-muted hover:bg-surface-2" @click="toggleLang">
          {{ locale === 'kk' ? 'RU' : 'ҚАЗ' }}
        </button>
        <div class="hidden min-w-0 text-right md:block">
          <p class="truncate text-small font-semibold">{{ s.me?.name }}</p>
          <p class="truncate text-caption text-muted">{{ s.me?.clinic_name ?? '' }}</p>
        </div>
        <button type="button" class="press grid size-10 shrink-0 place-items-center rounded-full text-muted hover:bg-surface-2" :aria-label="t('pro.logout')" :title="t('pro.logout')" @click="logout">
          <LogOut class="size-5" aria-hidden="true" />
        </button>
      </div>
    </header>
    <main class="mx-auto w-full max-w-6xl px-4 pt-6 pb-24">
      <RouterView />
    </main>
  </div>
</template>
