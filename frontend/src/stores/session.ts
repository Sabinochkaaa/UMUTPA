import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api, auth, ApiError } from '../api'
import type { CodeLogin, Family, WhoResult } from '../api/types'
import { tg } from '../composables/useTelegram'
import { applyServerLang } from '../i18n'

/** Сессия родственника: JWT + семья. В Mini App вход без кода по initData. */
export const useSession = defineStore('session', () => {
  const family = ref<Family | null>(null)
  const needCode = ref(false)

  async function loadFamily() {
    family.value = await api.family()
    applyServerLang(family.value.me.language)
    return family.value
  }

  /** true — вошли; false — нужен код (в Mini App → /app/link, в браузере → /login). */
  async function ensure(): Promise<boolean> {
    if (family.value) return true
    if (!auth.get() && tg) {
      const r = await api.authTelegram(tg.initData)
      if ('need_code' in r && r.need_code) { needCode.value = true; return false }
      auth.set((r as { token: string }).token)
    }
    if (!auth.get()) return false
    try {
      await loadFamily()
      return true
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        auth.clear()
        if (tg) return ensure() // тихий повторный вход по initData
        return false
      }
      throw e
    }
  }

  /** Вход по коду семьи. Без выбора участника вернёт «Кто вы?» (WhoResult), с выбором — войдёт и вернёт null. */
  async function loginCode(body: CodeLogin): Promise<WhoResult | null> {
    const r = await api.authCode(body)
    if ('need_who' in r) return r
    auth.set(r.token)
    await loadFamily()
    return null
  }

  /** Код из письма. Почта уже в семье — вход (null); новая — билет для входа кодом семьи. */
  async function loginEmail(email: string, code: string): Promise<string | null> {
    const r = await api.emailVerify(email, code)
    if ('email_ticket' in r) return r.email_ticket
    auth.set(r.token)
    await loadFamily()
    return null
  }

  async function linkTelegram(code: string, relation: string) {
    const r = await api.linkTelegram(tg?.initData ?? '', code, relation)
    auth.set(r.token)
    needCode.value = false
    await loadFamily()
  }

  function logout() {
    auth.clear()
    family.value = null
  }

  return { family, needCode, ensure, loadFamily, loginCode, loginEmail, linkTelegram, logout }
})
