import { onBeforeUnmount, onMounted } from 'vue'
import { useDocumentVisibility, useIntervalFn } from '@vueuse/core'
import { watch } from 'vue'

/** Опрос раз в ms. После возврата на вкладку — сразу. Ошибки не роняют цикл. */
export function usePolling(fn: () => Promise<unknown> | unknown, ms: number, immediate = true) {
  const run = async () => { try { await fn() } catch { /* следующий раз */ } }
  const { pause, resume, isActive } = useIntervalFn(run, ms, { immediate: false })
  const visible = useDocumentVisibility()
  watch(visible, (v) => { if (v === 'visible') run() })
  onMounted(() => { if (immediate) run(); resume() })
  onBeforeUnmount(pause)
  return { pause, resume, isActive, run }
}
