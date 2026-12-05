// v-reveal: блок плавно появляется, когда доезжает до экрана. v-reveal="120" — задержка в мс.
// v-count="1234" — число «набегает» от нуля, когда блок показан.
import type { Directive } from 'vue'

const io = typeof IntersectionObserver === 'undefined' ? null : new IntersectionObserver((entries) => {
  for (const e of entries) {
    if (!e.isIntersecting) continue
    e.target.classList.add('in')
    e.target.dispatchEvent(new CustomEvent('reveal'))
    io!.unobserve(e.target)
  }
}, { threshold: 0.12, rootMargin: '0px 0px -6% 0px' })

export const vReveal: Directive<HTMLElement, number | undefined> = {
  mounted(el, { value }) {
    el.classList.add('reveal')
    if (value) el.style.setProperty('--d', `${value}ms`)
    if (io) io.observe(el); else el.classList.add('in')
  },
  unmounted(el) { io?.unobserve(el) },
}

const reduced = () => typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches

export const vCount: Directive<HTMLElement, number> = {
  mounted(el, { value }) {
    const fmt = (n: number) => String(Math.round(n))
    if (!io || reduced() || !Number.isFinite(value)) { el.textContent = fmt(value); return }
    el.textContent = '0'
    el.addEventListener('reveal', () => {
      const t0 = performance.now(), dur = 1100
      const tick = (t: number) => {
        const k = Math.min(1, (t - t0) / dur)
        el.textContent = fmt(value * (1 - (1 - k) ** 3))
        if (k < 1) requestAnimationFrame(tick)
      }
      requestAnimationFrame(tick)
    }, { once: true })
    io.observe(el)
  },
  updated(el, { value, oldValue }) { if (value !== oldValue) el.textContent = String(Math.round(value)) },
  unmounted(el) { io?.unobserve(el) },
}
