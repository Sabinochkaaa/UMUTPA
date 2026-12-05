// Текущее время с шагом ms (часам с минутами не нужен requestAnimationFrame).
import { shallowRef } from 'vue'
import { useIntervalFn } from '@vueuse/core'

export function useClock(ms = 5_000) {
  const now = shallowRef(new Date())
  useIntervalFn(() => { now.value = new Date() }, ms)
  return now
}
