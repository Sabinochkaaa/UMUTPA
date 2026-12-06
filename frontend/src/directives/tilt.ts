// v-tilt: лёгкий 3D-наклон за курсором (только мышь, не на телефоне и не при «уменьшить движение»).
// v-tilt="8" — наибольший угол в градусах. Блик идёт за курсором через --tilt-x / --tilt-y (класс .tilt-glare).
import type { Directive } from 'vue'

const canTilt = () =>
  typeof matchMedia !== 'undefined' &&
  matchMedia('(hover: hover) and (pointer: fine)').matches &&
  !matchMedia('(prefers-reduced-motion: reduce)').matches

type El = HTMLElement & { _tilt?: { move: (e: PointerEvent) => void; leave: () => void } }

export const vTilt: Directive<El, number | undefined> = {
  mounted(el, { value }) {
    if (!canTilt()) return
    const max = value ?? 6
    let raf = 0
    const move = (e: PointerEvent) => {
      const r = el.getBoundingClientRect()
      const x = (e.clientX - r.left) / r.width - 0.5
      const y = (e.clientY - r.top) / r.height - 0.5
      cancelAnimationFrame(raf)
      raf = requestAnimationFrame(() => {
        el.style.transition = 'transform 160ms cubic-bezier(0.2, 0, 0, 1)'
        el.style.transform = `perspective(900px) rotateX(${(-y * max).toFixed(2)}deg) rotateY(${(x * max).toFixed(2)}deg) translateZ(0)`
        el.style.setProperty('--tilt-x', `${((x + 0.5) * 100).toFixed(1)}%`)
        el.style.setProperty('--tilt-y', `${((y + 0.5) * 100).toFixed(1)}%`)
      })
    }
    const leave = () => {
      cancelAnimationFrame(raf)
      el.style.transition = 'transform 520ms cubic-bezier(0.2, 0, 0, 1)'
      el.style.transform = ''
    }
    el.classList.add('tilt')
    el.addEventListener('pointermove', move)
    el.addEventListener('pointerleave', leave)
    el._tilt = { move, leave }
  },
  unmounted(el) {
    if (!el._tilt) return
    el.removeEventListener('pointermove', el._tilt.move)
    el.removeEventListener('pointerleave', el._tilt.leave)
  },
}
