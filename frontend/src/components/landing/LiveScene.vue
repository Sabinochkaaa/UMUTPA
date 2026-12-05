<script setup lang="ts">
// Живая сцена дня: колонка в центре, агенты переговариваются слева, справа «оживают» вещи —
// часы, таблетница, сообщение в Telegram, календарь, карта, отчёт. Сценарий идёт по кругу сам,
// пока блок на экране; шаг можно выбрать точками или поставить на паузу.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Bell, CalendarDays, Check, Ear, Home, MapPin, MessagesSquare, Pause, Play, ShieldCheck, Stethoscope, User } from 'lucide-vue-next'
import Speaker, { type SpeakerState } from '../speaker/Speaker.vue'

const { t } = useI18n()

type Who = 'schedule' | 'speaker' | 'elder' | 'listener' | 'duty' | 'companion' | 'doctor'
type Thing = 'clock' | 'pill' | 'pill-done' | 'tg' | 'day' | 'map' | 'report'
type Scene = { time: string; thing: Thing; lines: { who: Who; n: number }[] }

const scenes: Scene[] = [
  { time: '08:50', thing: 'clock', lines: [{ who: 'schedule', n: 1 }, { who: 'speaker', n: 2 }] },
  { time: '09:00', thing: 'pill', lines: [{ who: 'schedule', n: 3 }, { who: 'speaker', n: 4 }] },
  { time: '09:02', thing: 'pill-done', lines: [{ who: 'elder', n: 5 }, { who: 'listener', n: 6 }, { who: 'speaker', n: 7 }] },
  { time: '09:02', thing: 'tg', lines: [{ who: 'duty', n: 8 }] },
  { time: '11:30', thing: 'day', lines: [{ who: 'elder', n: 9 }, { who: 'companion', n: 10 }, { who: 'speaker', n: 11 }] },
  { time: '16:40', thing: 'map', lines: [{ who: 'duty', n: 12 }, { who: 'speaker', n: 13 }] },
  { time: '20:00', thing: 'report', lines: [{ who: 'doctor', n: 14 }] },
]
const meta: Record<Who, { icon: typeof Bell; cls: string }> = {
  schedule: { icon: CalendarDays, cls: 'bg-[#5B5FEF] text-white' },
  speaker: { icon: MessagesSquare, cls: 'bg-white text-[#1C1E2B]' },
  elder: { icon: User, cls: 'bg-[#D9F2E2] text-[#1E7B45]' },
  listener: { icon: Ear, cls: 'bg-[#18C8F0] text-[#06303B]' },
  duty: { icon: ShieldCheck, cls: 'bg-[#C3DD6A] text-[#2A3A00]' },
  companion: { icon: MessagesSquare, cls: 'bg-[#F255C8] text-white' },
  doctor: { icon: Stethoscope, cls: 'bg-[#FFC857] text-[#4A3200]' },
}

const LINE_MS = 2100
const si = ref(0) // сцена
const li = ref(0) // сколько реплик сцены уже показано
const playing = ref(true)
const visible = ref(false)
const root = ref<HTMLElement | null>(null)
let timer = 0

const scene = computed(() => scenes[si.value])
const shown = computed(() => scene.value.lines.slice(0, li.value))
const current = computed(() => shown.value[shown.value.length - 1])
const state = computed<SpeakerState>(() => {
  const w = current.value?.who
  if (!w) return 'idle'
  return w === 'speaker' ? 'speaking' : w === 'elder' ? 'listening' : 'thinking'
})
// вещь «срабатывает», когда сказана последняя реплика сцены
const fired = computed(() => li.value >= scene.value.lines.length)

function tick() {
  if (li.value < scene.value.lines.length) { li.value++; return }
  si.value = (si.value + 1) % scenes.length
  li.value = 1
}
function schedule() {
  clearTimeout(timer)
  if (!playing.value || !visible.value) return
  // после последней реплики даём рассмотреть вещь
  const hold = li.value >= scene.value.lines.length ? LINE_MS + 1400 : LINE_MS
  timer = window.setTimeout(() => { tick(); schedule() }, li.value === 0 ? 500 : hold)
}
function go(i: number) { si.value = i; li.value = 1; schedule() }
function toggle() { playing.value = !playing.value }
watch([playing, visible], schedule)

let io: IntersectionObserver | null = null
onMounted(() => {
  if (typeof IntersectionObserver === 'undefined') { visible.value = true; return }
  io = new IntersectionObserver(([e]) => { visible.value = e.isIntersecting }, { threshold: 0.25 })
  if (root.value) io.observe(root.value)
})
onBeforeUnmount(() => { clearTimeout(timer); io?.disconnect() })

const days = computed(() => [1, 2, 3, 4, 5, 6, 7].map((d) => t(`weekday_short.${d}`)))
const bars = [86, 100, 100, 71, 100, 100, 93]
</script>

<template>
  <section ref="root" class="scene relative overflow-hidden rounded-sheet p-5 text-white sm:p-8 lg:p-10" data-test="live-scene">
    <div class="scene-glow pointer-events-none absolute inset-0" aria-hidden="true" />
    <div class="relative">
      <div class="flex flex-wrap items-end justify-between gap-4">
        <div class="max-w-2xl">
          <p class="inline-flex h-8 items-center gap-2 rounded-full bg-white/10 px-3 text-caption font-semibold tracking-wide uppercase">
            <span class="size-2 animate-glow rounded-full bg-[#18C8F0]" /> {{ t('scene.eyebrow') }}
          </p>
          <h2 class="mt-4 text-h1 sm:text-display">{{ t('scene.title') }}</h2>
          <p class="mt-3 text-body text-white/70">{{ t('scene.sub') }}</p>
        </div>
        <div class="flex items-center gap-3">
          <span class="tabular rounded-full bg-white/10 px-4 py-2 text-h3" data-test="scene-time">{{ scene.time }}</span>
          <button type="button" class="press grid size-12 place-items-center rounded-full bg-white text-[#1C1E2B]" :aria-label="playing ? t('scene.pause') : t('scene.play')" @click="toggle">
            <Pause v-if="playing" class="size-5" /><Play v-else class="size-5" />
          </button>
        </div>
      </div>

      <div class="mt-8 grid gap-6 lg:grid-cols-[1fr_260px_1fr] lg:items-center">
        <!-- агенты переговариваются -->
        <div class="order-2 flex min-h-[176px] flex-col justify-end gap-2.5 lg:order-1 lg:min-h-[330px]" aria-live="off">
          <TransitionGroup name="bubble">
            <div v-for="l in shown" :key="`${si}-${l.n}`" class="flex items-end gap-2.5" :class="l.who === 'elder' ? 'flex-row-reverse' : ''">
              <span class="grid size-9 shrink-0 place-items-center rounded-full" :class="meta[l.who].cls"><component :is="meta[l.who].icon" class="size-4.5" /></span>
              <div class="max-w-[85%] rounded-[20px] px-4 py-2.5" :class="l.who === 'elder' ? 'rounded-br-md bg-[#D9F2E2] text-[#12351F]' : l.who === 'speaker' ? 'speak-bubble rounded-bl-md text-[#1C1E2B]' : 'rounded-bl-md bg-white/10 backdrop-blur'">
                <p class="text-caption font-semibold opacity-70">{{ t(`scene.who.${l.who}`) }}</p>
                <p class="text-small leading-snug sm:text-body">{{ t(`scene.l${l.n}`) }}</p>
              </div>
            </div>
          </TransitionGroup>
          <div v-if="playing && !fired" class="ml-11 flex h-6 items-center gap-1" aria-hidden="true">
            <span v-for="n in 3" :key="n" class="dot size-1.5 rounded-full bg-white/60" :style="{ animationDelay: `${n * 140}ms` }" />
          </div>
        </div>

        <!-- колонка -->
        <div class="order-1 mx-auto w-[168px] lg:order-2 lg:w-[240px]">
          <Speaker :state="state" dark class="animate-float" />
          <p class="mt-1 text-center text-caption text-white/55">{{ t('scene.concept') }}</p>
        </div>

        <!-- вещи -->
        <div class="order-3 min-h-[232px] lg:min-h-[330px]">
          <Transition name="thing" mode="out-in">
            <!-- часы и «через 10 минут» -->
            <div v-if="scene.thing === 'clock'" key="clock" class="thing">
              <p class="tabular text-[4.5rem] leading-none font-bold tracking-[-0.04em]">08<span class="colon">:</span>50</p>
              <div class="mt-5 flex items-center gap-3 rounded-[20px] bg-[#FFF0D2] p-4 text-[#8A5A00]" :class="fired ? 'animate-bounce-in' : 'opacity-0'">
                <Bell class="bell size-8 shrink-0" />
                <div><p class="text-small font-semibold">{{ t('elder.soon', { n: 10 }) }}</p><p class="text-h3">{{ t('scene.task') }}</p></div>
              </div>
            </div>

            <!-- таблетница -->
            <div v-else-if="scene.thing === 'pill' || scene.thing === 'pill-done'" key="pill" class="thing">
              <p class="text-small font-semibold text-white/60">{{ t('scene.pillbox') }}</p>
              <div class="mt-3 grid grid-cols-7 gap-1.5">
                <div v-for="(d, i) in days" :key="d" class="cell" :class="{ today: i === 5, open: i === 5 && (scene.thing === 'pill-done' || fired) }">
                  <span class="absolute inset-x-0 top-2 text-center text-[11px] font-bold opacity-70">{{ d }}</span>
                  <span class="lid">{{ d }}</span>
                  <span v-if="i >= 5" class="pill" :class="{ gone: i === 5 && scene.thing === 'pill-done' && li >= 1 }" />
                  <Check v-if="i < 5 || (i === 5 && scene.thing === 'pill-done' && fired)" class="absolute inset-x-0 bottom-2 mx-auto size-5 text-[#7BE0A0]" :class="i === 5 ? 'animate-bounce-in' : ''" :stroke-width="3" />
                </div>
              </div>
              <div class="mt-4 flex items-center gap-3 rounded-[20px] p-4" :class="scene.thing === 'pill-done' && fired ? 'animate-pop bg-[#D9F2E2] text-[#12351F]' : 'bg-white/10'">
                <img src="/icons/pill.webp" alt="" width="40" height="40" class="size-10" :class="scene.thing === 'pill' ? 'animate-float' : ''" />
                <p class="text-h3">{{ scene.thing === 'pill-done' && fired ? t('scene.pill_done') : t('scene.task') }}</p>
              </div>
            </div>

            <!-- сообщение семье -->
            <div v-else-if="scene.thing === 'tg'" key="tg" class="thing">
              <div class="rounded-[22px] bg-white p-4 text-[#1C1E2B] shadow-float" :class="fired ? 'animate-slide-in' : 'opacity-0'">
                <div class="flex items-center gap-2">
                  <img src="/app-icon-192.png" alt="" width="28" height="28" class="size-7 rounded-lg" />
                  <span class="text-small font-bold">Umutpa</span><span class="ml-auto text-caption text-[#676C80]">Telegram · 09:02</span>
                </div>
                <p class="mt-2 text-body">{{ t('scene.tg_done') }}</p>
                <div class="mt-3 flex gap-2 text-caption font-semibold">
                  <span class="rounded-full bg-[#EEF0F6] px-3 py-1.5">{{ t('scene.tg_thanks') }}</span>
                  <span class="rounded-full bg-[#EEF0F6] px-3 py-1.5">{{ t('scene.tg_open') }}</span>
                </div>
              </div>
              <p class="mt-3 text-small text-white/60">{{ t('scene.tg_hint') }}</p>
            </div>

            <!-- какой сегодня день -->
            <div v-else-if="scene.thing === 'day'" key="day" class="thing">
              <div class="mx-auto w-44 overflow-hidden rounded-[22px] bg-white text-center text-[#1C1E2B] shadow-float" :class="fired ? 'flip' : ''">
                <p class="bg-[#E5484D] py-1.5 text-small font-bold text-white">{{ t('weekday.6') }}</p>
                <p class="tabular py-3 text-[4rem] leading-none font-bold">5</p>
                <p class="pb-3 text-small font-semibold text-[#676C80]">{{ t('scene.month') }}</p>
              </div>
              <div class="mt-4 flex items-center gap-3 rounded-[20px] bg-white/10 p-3.5" :class="fired ? 'animate-fade-up' : 'opacity-0'">
                <span class="grid size-10 place-items-center rounded-full bg-[#F255C8] text-white"><User class="size-5" /></span>
                <p class="text-small sm:text-body">{{ t('scene.visit') }}</p>
              </div>
            </div>

            <!-- карта: вышла из домашней зоны -->
            <div v-else-if="scene.thing === 'map'" key="map" class="thing">
              <div class="map relative h-44 overflow-hidden rounded-[22px]">
                <span class="zone" /><span class="zone-ping" />
                <span class="absolute top-1/2 left-[38%] grid size-8 -translate-1/2 place-items-center rounded-full bg-white text-[#5B5FEF]"><Home class="size-4" /></span>
                <span class="walker"><MapPin class="size-7 fill-[#E5484D] text-white" /></span>
              </div>
              <div class="mt-3 flex items-center gap-3 rounded-[20px] bg-[#FDE6E4] p-3.5 text-[#C2352B]" :class="fired ? 'animate-bounce-in' : 'opacity-0'">
                <ShieldCheck class="size-7 shrink-0" /><p class="text-small font-semibold sm:text-body">{{ t('scene.map_alert') }}</p>
              </div>
            </div>

            <!-- сводка для врача -->
            <div v-else key="report" class="thing">
              <p class="text-small font-semibold text-white/60">{{ t('scene.report') }}</p>
              <div class="mt-3 flex h-32 items-end gap-2">
                <div v-for="(b, i) in bars" :key="i" class="flex h-full flex-1 flex-col justify-end gap-1.5">
                  <span class="bar rounded-t-lg" :class="b < 80 ? 'bg-[#FFC857]' : 'bg-[#7BE0A0]'" :style="{ height: `${b}%`, animationDelay: `${i * 90}ms` }" />
                  <span class="text-center text-caption text-white/60">{{ days[i] }}</span>
                </div>
              </div>
              <p class="mt-3 flex items-center gap-2 rounded-[20px] bg-white/10 p-3.5 text-small sm:text-body" :class="fired ? 'animate-fade-up' : 'opacity-0'">
                <Stethoscope class="size-6 shrink-0 text-[#FFC857]" /> {{ t('scene.report_text') }}
              </p>
            </div>
          </Transition>
        </div>
      </div>

      <!-- шаги сценария -->
      <div class="mt-8 flex flex-wrap items-center gap-2" role="tablist" :aria-label="t('scene.steps')">
        <button
          v-for="(s, i) in scenes" :key="i" type="button" role="tab" :aria-selected="i === si"
          class="step press h-10 rounded-full px-3.5 text-caption font-semibold tabular" :class="i === si ? 'bg-white text-[#1C1E2B]' : 'bg-white/10 text-white/70 hover:bg-white/20'"
          @click="go(i)"
        >
          {{ s.time }} · {{ t(`scene.s${i + 1}`) }}
        </button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.scene { background: linear-gradient(140deg, #14152B 0%, #1F2150 55%, #2A1F52 100%); }
.scene-glow {
  background:
    radial-gradient(38% 46% at 50% 44%, rgb(91 95 239 / .38), transparent 70%),
    radial-gradient(28% 34% at 12% 8%, rgb(24 200 240 / .16), transparent 70%),
    radial-gradient(30% 36% at 92% 90%, rgb(242 85 200 / .16), transparent 70%);
  animation: sway 14s ease-in-out infinite;
}
@keyframes sway { 0%, 100% { transform: scale(1) } 50% { transform: scale(1.08) translateY(-1.5%) } }

.speak-bubble { background: #fff; box-shadow: 0 0 0 2px rgb(138 91 255 / .55), 0 0 28px -4px rgb(24 200 240 / .7); }
.bubble-enter-active { transition: opacity 380ms var(--ease-soft), transform 380ms cubic-bezier(.34, 1.4, .64, 1); }
.bubble-leave-active { display: none; }
.bubble-enter-from { opacity: 0; transform: translateY(14px) scale(.96); }
.dot { animation: blink 1s ease-in-out infinite; }
@keyframes blink { 0%, 100% { opacity: .25; transform: translateY(0) } 50% { opacity: 1; transform: translateY(-3px) } }

.thing-enter-active { transition: opacity 360ms var(--ease-soft), transform 360ms var(--ease-soft); }
.thing-leave-active { transition: opacity 180ms ease; }
.thing-enter-from { opacity: 0; transform: translateY(14px) scale(.97); }
.thing-leave-to { opacity: 0; }
.thing { border-radius: 26px; background: rgb(255 255 255 / .06); border: 1px solid rgb(255 255 255 / .1); padding: 20px; }

.colon { animation: blink 1s steps(2, jump-none) infinite; }
.bell { transform-origin: 50% 10%; animation: bell 1.2s ease-in-out infinite; }
@keyframes bell { 0%, 50%, 100% { transform: rotate(0) } 10%, 30% { transform: rotate(14deg) } 20%, 40% { transform: rotate(-14deg) } }

/* таблетница: крышка сегодняшней ячейки откидывается, таблетка исчезает */
.cell { position: relative; height: 84px; border-radius: 12px; background: rgb(255 255 255 / .08); perspective: 240px; }
.cell.today { background: rgb(132 135 247 / .35); box-shadow: 0 0 0 2px #8487F7; }
.lid { position: absolute; inset: 0 0 auto 0; height: 30px; display: grid; place-items: center; border-radius: 12px 12px 4px 4px; background: rgb(255 255 255 / .16); font-size: 11px; font-weight: 700; transform-origin: 50% 0; transition: transform 700ms cubic-bezier(.34, 1.4, .64, 1); backface-visibility: hidden; }
.cell.today .lid { background: #8487F7; }
.cell.open .lid { transform: rotateX(-118deg); }
.pill { position: absolute; left: 50%; bottom: 12px; width: 22px; height: 11px; margin-left: -11px; border-radius: 999px; background: linear-gradient(90deg, #fff 50%, #F255C8 50%); transition: transform 600ms var(--ease-soft), opacity 600ms; }
.pill.gone { transform: translateY(-46px) scale(.4) rotate(120deg); opacity: 0; }

.flip { animation: flip 700ms var(--ease-soft) both; transform-origin: 50% 0; }
@keyframes flip { from { transform: perspective(500px) rotateX(-70deg); opacity: .2 } to { transform: none; opacity: 1 } }

.map { background:
  linear-gradient(rgb(255 255 255 / .07) 1px, transparent 1px) 0 0 / 100% 28px,
  linear-gradient(90deg, rgb(255 255 255 / .07) 1px, transparent 1px) 0 0 / 28px 100%, #1B2147; }
.zone, .zone-ping { position: absolute; top: 50%; left: 38%; width: 120px; height: 120px; margin: -60px 0 0 -60px; border-radius: 50%; }
.zone { background: rgb(123 224 160 / .16); border: 2px dashed rgb(123 224 160 / .8); }
.zone-ping { border: 2px solid rgb(229 72 77 / .8); animation: ripple 1.6s ease-out 1.6s infinite both; }
.walker { position: absolute; top: 50%; left: 38%; margin: -26px 0 0 -14px; animation: walk 3.4s var(--ease-soft) both; }
@keyframes walk { 0% { transform: translate(6px, 4px) } 35% { transform: translate(46px, -18px) } 70% { transform: translate(92px, -6px) } 100% { transform: translate(128px, -30px) } }

.bar { transform-origin: 50% 100%; animation: grow 700ms var(--ease-soft) both; }
@keyframes grow { from { transform: scaleY(0) } to { transform: scaleY(1) } }
@media (prefers-reduced-motion: reduce) { .scene-glow, .walker, .zone-ping { animation: none } .walker { transform: translate(128px, -30px) } }
</style>
