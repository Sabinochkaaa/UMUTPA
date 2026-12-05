// Umutpa — приложение для телефона. Внутри открывается наш сайт, поэтому приложение всегда в
// актуальном состоянии; сверху — то, чего сайт сам не умеет: уведомления телефона за 10, 5 минут
// и в срок, даже когда приложение закрыто, и экран, который не гаснет у близкого.
import { C, SITE, tokenFrom } from "./config"
import { syncReminders } from "./reminders"
import { geoState, startGeo } from "./geo"

const role = signal<"" | "family" | "elder">("").stored("umutpa.role")
const elderToken = signal("").stored("umutpa.elder")
const status = signal("")

const big = (label: string, sub: string, name: string, bg: string, fg: string, onTap: () => void) =>
  UIButton(UIColumn(
    UIText(label).style({ fontSize: 28, fontWeight: 700, color: fg }),
    UIText(sub).style({ fontSize: 17, color: fg, opacity: 0.8, marginTop: 4 }),
  ).style({ alignItems: "flex-start", width: "100%" }))
    .style({ backgroundColor: bg, borderRadius: 28, padding: 24, width: "100%", alignItems: "flex-start",
      $pressed: { opacity: 0.9, transform: "scale(0.97)", duration: 120 } })
    .named(name)
    .onClick(() => { device.vibrate("light"); onTap() })

// ---------------------------------------------------------------- сайт внутри приложения

let page: WebView | null = null

function openSite(path: string) {
  const url = SITE + path
  if (!WebView.supported) { openURL(url); return }
  page = WebView({ url, externalLinks: "open" })
  const back = UIWidget(
    UIButton(UIText("⋯").style({ fontSize: 22, color: C.ink })).named("menu").onClick(() => Router.pop()),
  ).style({ top: "safe-top", left: 6, width: 34, height: 34, borderRadius: 17, alignItems: "center",
    justifyContent: "center", backgroundColor: "rgba(255,255,255,0.55)", opacity: 0.6 })
  page.widgets(back)
  Router.push(page)
}

app.onBack(() => {
  // «Назад» на Android: сначала по истории сайта, потом к выбору
  if (page) page.canGoBack().then((can) => { if (can) page!.goBack(); else Router.pop() })
  else Router.pop()
})

// ---------------------------------------------------------------- близкий: ссылка экрана

async function startElder(token: string) {
  elderToken.value = token
  role.value = "elder"
  app.setKeepAwake(true) // экран близкого не гаснет
  openSite(`/e/${token}`)
  startGeo(token) // родные видят на карте, где человек
  try {
    const n = await syncReminders(token)
    status.value = n ? `Еске салу қойылды: ${n}` : ""
  } catch (e) {
    console.log(`[reminders] ${(e as Error).message}`)
  }
}

const linkInput = UIInput({ placeholder: "https://…/e/…", type: "url", autocapitalize: "none", autocorrect: false })
  .style({ backgroundColor: C.surface, borderRadius: 18, padding: 16, fontSize: 17, color: C.ink, width: "100%",
    borderWidth: 1, borderColor: C.line })
  .named("link")
const linkError = signal("")

const elderSetup = UIScreen(
  UIText("Жақыныңыздың экраны").style({ fontSize: 28, fontWeight: 700, color: C.ink }),
  UIText("Экран близкого").style({ fontSize: 18, color: C.muted, marginBottom: 12 }),
  UIText("Кабинеттегі «Жақын» бөлімінен сілтемені көшіріп, осында қойыңыз.\n"
    + "Скопируйте ссылку экрана в кабинете, раздел «Близкий», и вставьте сюда.")
    .style({ fontSize: 16, color: C.muted, marginBottom: 12 }),
  linkInput,
  UIText(() => linkError.value).style({ fontSize: 15, color: C.coral, marginTop: 8 }),
  UIButton(UIText("Дайын · Готово").style({ fontSize: 22, fontWeight: 700, color: "#FFFFFF" }))
    .style({ backgroundColor: C.primary, borderRadius: 40, padding: 20, width: "100%", alignItems: "center",
      marginTop: 16, $pressed: { opacity: 0.85 } })
    .named("save")
    .onClick(() => {
      const t = tokenFrom(linkInput.value)
      if (!t) { linkError.value = "Сілтеме дұрыс емес · Ссылка не подходит"; return }
      linkError.value = ""
      Router.pop()
      startElder(t)
    }),
).style({ backgroundColor: C.canvas, p: 24, pt: "safe-top", gap: 4, justifyContent: "center" }).named("elder-setup")

// ---------------------------------------------------------------- выбор

// Кольцо как у колонки Umutpa: мягко «дышит», пока открыт главный экран
const ring = UIColumn(
  UIColumn().style({ width: 14, height: 14, borderRadius: 7, backgroundColor: "#18C8F0" }),
).style({ width: 44, height: 44, borderRadius: 22, borderWidth: 3, borderColor: C.primary,
  alignItems: "center", justifyContent: "center" })

const title = UIRow(
  ring,
  UIText("Umutpa").style({ fontSize: 40, fontWeight: 800, color: C.primary }),
).style({ gap: 12, alignItems: "center" })
const sub = UIText("Жақындарға қамқорлық · Забота о близких").style({ fontSize: 17, color: C.muted, marginBottom: 20 })
const family = big("Отбасы", "Семья: кабинет, задачи, отчёт", "family", C.primary, "#FFFFFF", () => {
  role.value = "family"
  openSite("/app")
})
const elder = big("Жақыным", "Экран близкого: крупно и голосом", "elder", C.surface, C.ink, () => {
  if (elderToken.value) startElder(elderToken.value)
  else Router.push(elderSetup)
})
const relink = UIButton(UIText("Басқа сілтеме · Другая ссылка").style({ fontSize: 15, color: C.muted }))
  .style({ $pressed: { opacity: 0.6 } })
  .named("relink").onClick(() => Router.push(elderSetup))

let pulse: { cancel(): void } | null = null
const enter = () => {
  // элементы поднимаются «лесенкой», кольцо начинает пульсировать
  ;[title, sub, family, elder, relink].forEach((el, i) =>
    el.animateFrom({ opacity: 0, transform: "translateY(24px)", duration: 380, delay: i * 80 }))
  pulse?.cancel()
  pulse = ring.animateTo({ transform: "scale(1.12)", opacity: 0.6, duration: 1100, loop: true })
}

const home = UIScreen(
  title, sub, family, elder, relink,
  UIButton(UIText("Орын өшірулі — Баптаулар · Местоположение выключено — Настройки")
    .style({ fontSize: 16, fontWeight: 600, color: C.ink }))
    .style({ backgroundColor: C.surface, borderRadius: 18, padding: 16, width: "100%",
      display: () => (geoState.value === "denied" ? "flex" : "none") })
    .named("geo-settings").onClick(() => permissions.openSettings()),
  UIText(() => status.value).style({ fontSize: 14, color: C.muted }).named("status"),
).style({ backgroundColor: C.canvas, p: 24, pt: "safe-top", gap: 14, justifyContent: "center" }).named("home")
  .onOpen(enter)

Router.init(home)

// В прошлый раз выбрали — сразу туда
if (role.value === "family") openSite("/app")
else if (role.value === "elder" && elderToken.value) startElder(elderToken.value)

// Расписание меняется: обновляем уведомления при возвращении в приложение и раз в 30 минут
const resync = () => {
  if (role.value !== "elder" || !elderToken.value) return
  syncReminders(elderToken.value).catch(() => {})
  startGeo(elderToken.value) // после «Разрешить» в настройках — снова пробуем
}
app.addEventListener("resume", resync)
setInterval(resync, 30 * 60_000)

notifications.onTap(() => {
  if (elderToken.value && !page) startElder(elderToken.value)
})
