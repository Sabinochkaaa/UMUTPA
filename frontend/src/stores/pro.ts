import { defineStore } from 'pinia'
import { ref } from 'vue'
import { ApiError, proAuth } from '../api'
import { pro, type Staff } from '../api/pro'
import { tg } from '../composables/useTelegram'

/** Сессия сотрудника. В Mini App — тихий вход по Telegram, если он привязан к сотруднику. */
export const useProSession = defineStore('pro', () => {
  const me = ref<Staff | null>(null)

  async function ensure(): Promise<boolean> {
    if (me.value) return true
    if (!proAuth.get() && tg) {
      const r = await pro.loginTelegram(tg.initData).catch(() => null)
      if (r && 'token' in r) proAuth.set(r.token)
    }
    if (!proAuth.get()) return false
    try {
      me.value = await pro.me()
      return true
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) { proAuth.clear(); return false }
      throw e
    }
  }

  async function login(login: string, password: string) {
    const r = await pro.login(login, password)
    proAuth.set(r.token)
    me.value = r.staff
  }

  function signedIn(token: string, staff: Staff) {
    proAuth.set(token)
    me.value = staff
  }

  function logout() {
    proAuth.clear()
    me.value = null
  }

  const home = (s: Staff | null = me.value) =>
    !s ? '/pro/login' : s.role === 'admin' ? '/pro/admin' : s.role === 'volunteer' ? '/pro/volunteer' : '/pro/patients'

  return { me, ensure, login, signedIn, logout, home }
})
