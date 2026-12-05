// Общие классы и форматирование для кабинета сотрудников.
export const field =
  'h-12 w-full rounded-2xl border-[1.5px] border-line bg-surface px-4 text-ink placeholder:text-faint field-focus focus:outline-none focus-visible:border-indigo'
export const area =
  'min-h-24 w-full rounded-2xl border-[1.5px] border-line bg-surface px-4 py-3 text-ink placeholder:text-faint field-focus focus:outline-none focus-visible:border-indigo'
export const label = 'mb-1.5 block text-small font-semibold text-muted'
export const card = 'rounded-card bg-surface p-5 shadow-soft'
export const pill = 'inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-caption font-semibold'

const TZ = 'Asia/Almaty'
export const dt = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString('ru-RU', { timeZone: TZ, day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—'
export const d = (iso: string | null | undefined) =>
  iso ? new Date(iso.length === 10 ? `${iso}T12:00:00Z` : iso).toLocaleDateString('ru-RU', { timeZone: TZ, day: '2-digit', month: '2-digit', year: 'numeric' }) : '—'

/** datetime-local (время Алматы) → ISO с поясом +05:00. */
export const localToIso = (v: string) => (v ? `${v}:00+05:00` : '')

export const age = (year: number | null) => (year ? new Date().getFullYear() - year : null)
