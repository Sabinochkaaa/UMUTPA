// Адреса: сайт (кабинет семьи и экран близкого) и API на Railway.
export const SITE = "https://umutpa-site.vercel.app"
export const API = "https://umutpa-production.up.railway.app"

export const C = {
  primary: "#5B5FEF",
  canvas: "#F4F5FA",
  surface: "#FFFFFF",
  ink: "#1C1E2B",
  muted: "#676C80",
  line: "#E3E6EE",
  coral: "#C2352B",
}

/** Токен экрана близкого из ссылки «…/e/<токен>» или из самого токена. */
export function tokenFrom(text: string): string | null {
  const s = text.trim()
  const m = /\/e\/([A-Za-z0-9_-]{16,})/.exec(s)
  if (m) return m[1]
  return /^[A-Za-z0-9_-]{16,}$/.test(s) ? s : null
}
