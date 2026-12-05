// Уведомления в самом телефоне: за 10 минут, за 5 минут и в момент дела.
// Их ставит устройство, поэтому они придут, даже если приложение закрыто.
import { API } from "./config"

type Slot = { task_id: number, title: string, at: string, soon_10: string, soon_5: string, now: string }
const MAX = 60 // iOS держит до 64 запланированных уведомлений

export async function syncReminders(token: string): Promise<number> {
  if (!notifications.supported) return 0
  const res = await fetch(`${API}/api/elder/${token}/schedule`)
  if (res.status !== 200) throw new Error(`schedule ${res.status}`)
  const data = res.json<{ slots: Slot[] }>()
  notifications.cancelAll()
  const now = Date.now()
  let n = 0
  for (const s of data.slots) {
    const at = Date.parse(s.at)
    for (const [lead, body] of [[10, s.soon_10], [5, s.soon_5], [0, s.now]] as [number, string][]) {
      const when = at - lead * 60_000
      if (when < now + 5_000 || n >= MAX) continue
      await notifications.schedule({
        id: `${s.task_id}-${at}-${lead}`,
        title: lead ? `${s.title} · ${lead} мин` : s.title,
        body,
        at: when,
        data: { screen: "elder" },
      })
      n++
    }
  }
  console.log(`[reminders] scheduled ${n}`)
  return n
}
