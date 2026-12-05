// Telegram Mini App: свой composable без библиотек (ТЗ, «Telegram Mini App»).
// В обычном браузере initData пустая — все методы молча ничего не делают.
import { onBeforeUnmount, onMounted, watch, type Ref } from 'vue'

interface TgButton {
  text: string
  isVisible: boolean
  setText(t: string): TgButton
  setParams(p: Record<string, unknown>): TgButton
  show(): TgButton
  hide(): TgButton
  enable(): TgButton
  disable(): TgButton
  showProgress(leaveActive?: boolean): TgButton
  hideProgress(): TgButton
  onClick(cb: () => void): TgButton
  offClick(cb: () => void): TgButton
}
interface WebApp {
  initData: string
  initDataUnsafe: { user?: { id: number; first_name: string; last_name?: string; photo_url?: string; language_code?: string }; start_param?: string }
  version: string
  platform: string
  colorScheme: 'light' | 'dark'
  isVersionAtLeast(v: string): boolean
  ready(): void
  expand(): void
  close(): void
  setHeaderColor(c: string): void
  setBackgroundColor(c: string): void
  setBottomBarColor?(c: string): void
  disableVerticalSwipes?(): void
  enableClosingConfirmation(): void
  disableClosingConfirmation(): void
  onEvent(e: string, cb: () => void): void
  offEvent(e: string, cb: () => void): void
  showConfirm(msg: string, cb: (ok: boolean) => void): void
  showAlert(msg: string, cb?: () => void): void
  openLink(url: string): void
  openTelegramLink(url: string): void
  BackButton: { show(): void; hide(): void; onClick(cb: () => void): void; offClick(cb: () => void): void }
  MainButton: TgButton
  SecondaryButton?: TgButton
  HapticFeedback: { notificationOccurred(t: 'success' | 'error' | 'warning'): void; selectionChanged(): void; impactOccurred(s: 'light' | 'medium'): void }
}

declare global {
  interface Window { Telegram?: { WebApp: WebApp } }
}

export const tg: WebApp | null = window.Telegram?.WebApp?.initData ? window.Telegram.WebApp : null
export const inTelegram = tg !== null
const atLeast = (v: string) => !!tg && tg.isVersionAtLeast(v)

const CANVAS = { light: '#F5F4F0', dark: '#0B0B0C' }

/** Тема кабинета: в Mini App по colorScheme, в браузере по prefers-color-scheme. Экран пожилого не вызывает. */
export function applyCabinetTheme() {
  const media = window.matchMedia('(prefers-color-scheme: dark)')
  const set = () => {
    const dark = tg ? tg.colorScheme === 'dark' : media.matches
    document.documentElement.classList.toggle('dark', dark)
    if (tg) {
      const c = dark ? CANVAS.dark : CANVAS.light
      tg.setHeaderColor(c)
      tg.setBackgroundColor(c)
      if (atLeast('7.10')) tg.setBottomBarColor?.(c)
    }
    document.querySelector('meta[name=theme-color]')?.setAttribute('content', dark ? CANVAS.dark : CANVAS.light)
  }
  set()
  if (tg) tg.onEvent('themeChanged', set)
  else media.addEventListener('change', set)
}

export function initTelegram() {
  if (!tg) return
  tg.expand()
  if (atLeast('7.7')) tg.disableVerticalSwipes?.()
  requestAnimationFrame(() => tg.ready())
}

export const haptic = {
  success: () => tg?.HapticFeedback.notificationOccurred('success'),
  error: () => tg?.HapticFeedback.notificationOccurred('error'),
  select: () => tg?.HapticFeedback.selectionChanged(),
}

/** BackButton Telegram на вложенных экранах. */
export function useBackButton(onBack: () => void) {
  if (!tg) return
  onMounted(() => { tg.BackButton.onClick(onBack); tg.BackButton.show() })
  onBeforeUnmount(() => { tg.BackButton.offClick(onBack); tg.BackButton.hide() })
}

/**
 * MainButton (и SecondaryButton с Bot API 7.10). Возвращает true, если кнопка Telegram
 * используется — тогда экран не рисует свою главную кнопку, а нижнее меню скрыто.
 */
export function useMainButton(opts: {
  text: Ref<string>
  onClick: () => void
  loading?: Ref<boolean>
  disabled?: Ref<boolean>
  secondary?: { text: Ref<string>; onClick: () => void }
}): boolean {
  if (!tg) return false
  const mb = tg.MainButton
  const sb = opts.secondary && atLeast('7.10') ? tg.SecondaryButton : undefined
  const sync = () => {
    mb.setText(opts.text.value)
    if (opts.disabled?.value) mb.disable(); else mb.enable()
    if (opts.loading?.value) mb.showProgress(false); else mb.hideProgress()
    if (sb && opts.secondary) sb.setText(opts.secondary.text.value)
  }
  onMounted(() => {
    sync()
    mb.onClick(opts.onClick)
    mb.show()
    if (sb && opts.secondary) { sb.onClick(opts.secondary.onClick); sb.show() }
    document.documentElement.classList.add('tg-main-button')
  })
  watch([opts.text, () => opts.loading?.value, () => opts.disabled?.value, () => opts.secondary?.text.value], sync)
  onBeforeUnmount(() => {
    mb.offClick(opts.onClick)
    mb.hide()
    if (sb && opts.secondary) { sb.offClick(opts.secondary.onClick); sb.hide() }
    document.documentElement.classList.remove('tg-main-button')
  })
  return true
}

/** Подтверждение: в Telegram showConfirm, в браузере confirm(). */
export function confirmDialog(message: string): Promise<boolean> {
  return new Promise((res) => (tg ? tg.showConfirm(message, res) : res(window.confirm(message))))
}

export function closingConfirmation(on: boolean) {
  if (!tg) return
  if (on) tg.enableClosingConfirmation(); else tg.disableClosingConfirmation()
}

/** start_param → адрес экрана (таблица в ТЗ). */
export function startParamRoute(p: string | undefined): string {
  if (!p || p === 'today') return '/app'
  let m = p.match(/^draft_(\d+)$/)
  if (m) return `/app/drafts/${m[1]}`
  m = p.match(/^task_(\d+)$/)
  if (m) return `/app/tasks/${m[1]}`
  if (p === 'report_day') return '/app/report?period=day'
  if (p === 'report_week') return '/app/report?period=week'
  if (p === 'people') return '/app/people'
  return '/app'
}

export function openTelegramBot(start?: string) {
  const bot = import.meta.env.VITE_BOT_USERNAME as string | undefined
  const url = bot ? `https://t.me/${bot}${start ? `?start=${start}` : ''}` : 'https://t.me/'
  if (tg) tg.openTelegramLink(url); else window.open(url, '_blank', 'noopener')
}

export function inviteLink(code: string) {
  const bot = import.meta.env.VITE_BOT_USERNAME as string | undefined
  return bot ? `https://t.me/${bot}?start=${code}` : `${location.origin}/login?code=${code}`
}
