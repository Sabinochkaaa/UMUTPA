// «Мой кружок»: своя карточка родственника создаётся по требованию и открывается сразу у камеры.
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import type { Card } from '../api/types'
import { useSession } from '../stores/session'

export function useMyCircle() {
  const router = useRouter()
  const session = useSession()
  const opening = ref(false)
  const failed = ref(false)

  /** Есть ли у меня уже кружок в списке карточек. */
  const hasMine = (cards: Card[] | null) =>
    !!cards?.some((c) => c.relative_id === session.family?.me.id && !!c.video_url)

  async function open() {
    opening.value = true
    failed.value = false
    try {
      const c = await api.myCard()
      await router.push({ path: `/app/people/${c.id}`, query: { rec: '1' } })
    } catch {
      failed.value = true
    } finally {
      opening.value = false
    }
  }
  return { open, opening, failed, hasMine }
}
