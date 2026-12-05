// Короткое подтверждение действия («Сақталды»): видно, что произошло (ТЗ, UX-принципы).
import { ref } from 'vue'

const text = ref('')
let timer: ReturnType<typeof setTimeout> | undefined

export function useToast() {
  function show(s: string, ms = 2200) {
    text.value = s
    clearTimeout(timer)
    timer = setTimeout(() => (text.value = ''), ms)
  }
  return { text, show }
}
