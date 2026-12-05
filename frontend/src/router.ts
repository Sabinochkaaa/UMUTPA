import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { useSession } from './stores/session'
import { applyCabinetTheme, inTelegram, startParamRoute, tg } from './composables/useTelegram'

// Карта продукта (Структура и контент, раздел 1). Страницы грузятся по требованию.
const app: RouteRecordRaw[] = [
  { path: '', component: () => import('./pages/app/TodayPage.vue') },
  { path: 'add', component: () => import('./pages/app/AddPage.vue'), meta: { nested: true } },
  { path: 'drafts/:id', component: () => import('./pages/app/DraftPage.vue'), meta: { nested: true } },
  { path: 'drafts/:id/saved', component: () => import('./pages/app/SavedPage.vue'), meta: { nested: true } },
  { path: 'schedule', component: () => import('./pages/app/SchedulePage.vue') },
  { path: 'tasks/new', component: () => import('./pages/app/TaskPage.vue'), meta: { nested: true } },
  { path: 'tasks/:id', component: () => import('./pages/app/TaskPage.vue'), meta: { nested: true } },
  { path: 'people', component: () => import('./pages/app/PeoplePage.vue') },
  { path: 'people/new', component: () => import('./pages/app/CardPage.vue'), meta: { nested: true } },
  { path: 'people/:id', component: () => import('./pages/app/CardPage.vue'), meta: { nested: true } },
  { path: 'map', component: () => import('./pages/app/MapPage.vue') },
  { path: 'memories', component: () => import('./pages/app/MemoriesPage.vue'), meta: { nested: true } },
  { path: 'report', component: () => import('./pages/app/ReportPage.vue') },
  { path: 'doctor', component: () => import('./pages/app/DoctorPage.vue'), meta: { nested: true } },
  { path: 'family', component: () => import('./pages/app/FamilyPage.vue'), meta: { nested: true } },
]

const routes: RouteRecordRaw[] = [
  { path: '/', component: () => import('./pages/landing/LandingPage.vue'), meta: { cabinet: true } },
  { path: '/login', component: () => import('./pages/auth/LoginPage.vue'), meta: { cabinet: true } },
  { path: '/new', component: () => import('./pages/auth/NewFamilyPage.vue'), meta: { cabinet: true } },
  { path: '/app/link', component: () => import('./pages/auth/LinkPage.vue'), meta: { cabinet: true } },
  { path: '/app', component: () => import('./layouts/AppLayout.vue'), children: app, meta: { auth: true, cabinet: true } },
  // экран пожилого: без входа, по секретному токену, всегда светлый
  { path: '/e/:token', component: () => import('./pages/elder/ElderPage.vue') },
  { path: '/e/:token/who', component: () => import('./pages/elder/WhoPage.vue') },
  { path: '/e/:token/me', component: () => import('./pages/elder/AboutPage.vue') },
  { path: '/e/:token/lost', component: () => import('./pages/elder/LostPage.vue') },
  { path: '/e/:token/talk', component: () => import('./pages/elder/CompanionPage.vue') },
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

export const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: (_to, _from, saved) => saved ?? { top: 0 },
})

let themed = false
let firstNav = true
router.beforeEach(async (to) => {
  if (to.meta.cabinet && !themed) { applyCabinetTheme(); themed = true }
  // Mini App открывается на /app или на экране из start_param
  if (firstNav) {
    firstNav = false
    if (inTelegram && (to.path === '/' || to.path === '/login')) return startParamRoute(tg?.initDataUnsafe.start_param)
    if (inTelegram && to.path === '/app' && tg?.initDataUnsafe.start_param) {
      const target = startParamRoute(tg.initDataUnsafe.start_param)
      if (target !== '/app') return target
    }
  }
  if (to.matched.some((r) => r.meta.auth)) {
    const s = useSession()
    const ok = await s.ensure().catch(() => false)
    if (!ok) return inTelegram ? '/app/link' : { path: '/login', query: { next: to.fullPath } }
  }
})
