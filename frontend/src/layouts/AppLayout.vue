<script setup lang="ts">
// Кабинет родственника. До 1023 px — плавающее нижнее меню (пилюля 64 px, стекло) + чёрный круг «+».
// От 1024 px — боковое меню слева, контент не шире 1120 px. В Telegram, когда видна MainButton, меню скрыто.
import { computed } from 'vue'
import { useRoute, RouterLink, RouterView } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { House, CalendarDays, Users, ChartPie, Plus, Settings } from 'lucide-vue-next'
import { haptic, useBackButton } from '../composables/useTelegram'
import OfflineBar from '../components/ui/OfflineBar.vue'
import { MOCK } from '../api'
import { useRouter } from 'vue-router'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const tabs = [
  { to: '/app', key: 'nav.today', icon: House, exact: true },
  { to: '/app/schedule', key: 'nav.schedule', icon: CalendarDays },
  { to: '/app/people', key: 'nav.people', icon: Users },
  { to: '/app/report', key: 'nav.report', icon: ChartPie },
]
const isActive = (tab: (typeof tabs)[number]) => (tab.exact ? route.path === tab.to : route.path.startsWith(tab.to))
// Вложенные экраны: свой заголовок и BackButton Telegram вместо меню
const nested = computed(() => route.meta.nested === true)
useBackButton(() => { if (nested.value) router.back() })
</script>

<template>
  <div class="app-h bg-canvas">
    <OfflineBar />
    <!-- боковое меню, lg -->
    <aside class="fixed inset-y-0 left-0 hidden w-64 flex-col gap-2 border-r border-line bg-surface px-4 py-6 lg:flex">
      <RouterLink to="/app" class="mb-4 flex items-center gap-2 px-3 text-h3"><img src="/app-icon-192.png" alt="" class="size-8 rounded-lg" /> Umutpa</RouterLink>
      <RouterLink to="/app/add" class="press mb-3 flex h-12 items-center justify-center gap-2 rounded-full bg-ink font-semibold text-on-ink">
        <Plus class="size-5" /> {{ t('nav.add') }}
      </RouterLink>
      <RouterLink v-for="tab in tabs" :key="tab.to" :to="tab.to" class="press flex h-12 items-center gap-3 rounded-full px-4 font-medium" :class="isActive(tab) ? 'bg-ink text-on-ink' : 'text-ink hover:bg-surface-2'">
        <component :is="tab.icon" class="size-5" /> {{ t(tab.key) }}
      </RouterLink>
      <RouterLink to="/app/family" class="press mt-auto flex h-12 items-center gap-3 rounded-full px-4 font-medium" :class="route.path.startsWith('/app/family') ? 'bg-ink text-on-ink' : 'hover:bg-surface-2'">
        <Settings class="size-5" /> {{ t('nav.family') }}
      </RouterLink>
      <p v-if="MOCK" class="px-4 text-caption text-muted">Демо без сервера</p>
    </aside>

    <main class="mx-auto w-full max-w-[1120px] pb-36 lg:pb-12 lg:pl-64">
      <RouterView v-slot="{ Component }">
        <component :is="Component" />
      </RouterView>
    </main>

    <!-- нижнее меню, до lg -->
    <nav v-if="!nested" class="nav-bar safe-b pointer-events-none fixed inset-x-0 bottom-0 z-30 flex items-end justify-center gap-2 px-3 pb-3 min-[360px]:gap-3 min-[360px]:px-4 lg:hidden" :aria-label="t('nav.today')">
      <div class="glass pointer-events-auto flex h-16 items-center gap-1 rounded-full p-2 shadow-float">
        <RouterLink
          v-for="tab in tabs" :key="tab.to" :to="tab.to"
          class="press flex h-12 items-center justify-center gap-2 rounded-full transition-[background-color,padding] duration-200 ease-soft"
          :class="isActive(tab) ? 'min-w-12 bg-ink px-3 text-on-ink min-[360px]:px-4' : 'w-12 text-ink'"
          :aria-label="t(tab.key)" :aria-current="isActive(tab) ? 'page' : undefined"
          @click="haptic.select()"
        >
          <component :is="tab.icon" class="size-6" :stroke-width="2" />
          <span v-if="isActive(tab)" class="hidden text-small font-semibold min-[360px]:inline">{{ t(tab.key) }}</span>
        </RouterLink>
      </div>
      <RouterLink to="/app/add" class="press pointer-events-auto grid size-14 shrink-0 place-items-center rounded-full bg-ink text-on-ink shadow-float min-[360px]:size-16" :aria-label="t('nav.add')">
        <Plus class="size-7" :stroke-width="2.5" />
      </RouterLink>
    </nav>
  </div>
</template>

<style scoped>
/* MainButton Telegram видна — нашего меню нет, чтобы не было двух панелей */
:global(html.tg-main-button) .nav-bar { display: none; }
</style>
