<script setup lang="ts">
// Добавить задачи (/app/add): свободный текст или фото рецепта → агент-приёмщик → черновик.
// Голосом (P2): у API нет голосового входа для черновика, голосовое принимает бот в Telegram —
// кнопка показана неактивной с подсказкой.
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { ArrowRight, Camera, Mic, X, Loader2 } from 'lucide-vue-next'
import { api, ApiError } from '../../api'
import { haptic, useMainButton } from '../../composables/useTelegram'
import Chip from '../../components/ui/Chip.vue'
import Button from '../../components/ui/Button.vue'
import PageTitle from '../../components/ui/PageTitle.vue'
import BottomBar from '../../components/app/BottomBar.vue'

const { t } = useI18n()
const router = useRouter()
const route = useRoute()

const text = ref('')
const image = ref<string | null>(null)
const loading = ref(false)
const error = ref<'agent' | 'network' | null>(null)
const voiceNote = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)
const area = ref<HTMLTextAreaElement | null>(null)

const canSend = computed(() => !!text.value.trim() || !!image.value)

const tpl = ['core.tpl_med', 'core.tpl_doctor', 'core.tpl_walk'] as const
const chipLabel = { 'core.tpl_med': 'add.chips.daily_med', 'core.tpl_doctor': 'add.chips.doctor', 'core.tpl_walk': 'add.chips.walk' } as const
function insert(key: (typeof tpl)[number]) {
  const s = t(key)
  const cur = text.value.trimEnd()
  text.value = cur ? `${cur.replace(/[.,;]?$/, '.')} ${s}` : s
  area.value?.focus()
}

function pickPhoto(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0]
  if (!file) return
  const r = new FileReader()
  r.onload = () => (image.value = String(r.result))
  r.readAsDataURL(file)
  ;(e.target as HTMLInputElement).value = ''
}

async function submit() {
  if (!canSend.value || loading.value) return
  loading.value = true
  error.value = null
  try {
    const d = await api.createDraft({ text: text.value.trim() || undefined, image_data_url: image.value ?? undefined })
    haptic.success()
    router.push(`/app/drafts/${d.id}`)
  } catch (e) {
    haptic.error()
    // 503 и прочие ошибки сервера — агент недоступен; 0 — нет сети
    error.value = e instanceof ApiError && e.status === 0 ? 'network' : 'agent'
  } finally {
    loading.value = false
  }
}

// Текст из композера на компьютере: ?text=… подставляется, с go=1 сразу уходит агенту
onMounted(() => {
  const q = route.query.text
  if (typeof q === 'string' && q.trim()) {
    text.value = q
    if (route.query.go === '1') submit()
  }
})

const mainText = computed(() => (loading.value ? t('add.reading') : t('action.parse')))
const tgMain = useMainButton({ text: mainText, onClick: submit, loading, disabled: computed(() => !canSend.value) })
</script>

<template>
  <div class="mx-auto max-w-2xl px-5 pt-6 pb-28 lg:mx-0 lg:max-w-none lg:px-0 lg:pt-0 lg:pb-0">
    <PageTitle :title="t('add.title')" :subtitle="t('add.subtitle')" />

    <form class="relative" @submit.prevent="submit">
      <textarea
        ref="area" v-model="text" :placeholder="t('add.placeholder')" :aria-label="t('add.title')"
        class="block min-h-[160px] w-full resize-y rounded-tile border-[1.5px] border-line bg-surface p-4 pr-16 pb-16 text-body text-ink shadow-soft outline-none placeholder:text-muted field-focus focus:border-indigo"
        :disabled="loading"
        @keydown.ctrl.enter="submit" @keydown.meta.enter="submit"
      />
      <button
        type="submit" :aria-label="t('core.send')" :disabled="!canSend || loading"
        class="press btn btn-primary absolute right-3 bottom-3 grid size-12 place-items-center rounded-full bg-primary text-on-primary shadow-[0_6px_16px_-6px_rgb(91_95_239/0.5)] disabled:opacity-30 disabled:shadow-none"
      >
        <Loader2 v-if="loading" class="size-5 animate-spin" aria-hidden="true" />
        <ArrowRight v-else class="size-5" :stroke-width="2.5" aria-hidden="true" />
      </button>
    </form>

    <p v-if="loading" class="mx-fade mt-3 flex items-center gap-2 text-small font-medium text-indigo" role="status">
      <Loader2 class="size-4 animate-spin" aria-hidden="true" /> {{ t('add.reading') }}
    </p>

    <!-- фото рецепта -->
    <div v-if="image" class="mx-pop mt-4 flex items-center gap-3 rounded-tile bg-surface shadow-soft p-3">
      <img :src="image" alt="" class="size-14 rounded-thumb object-cover" />
      <span class="min-w-0 flex-1 text-small font-medium">{{ t('core.photo_attached') }}</span>
      <button type="button" class="press grid size-12 place-items-center rounded-full bg-surface-2" :aria-label="t('draft.remove')" @click="image = null">
        <X class="size-5" aria-hidden="true" />
      </button>
    </div>

    <div class="mt-4 flex flex-wrap gap-2">
      <button type="button" class="press inline-flex min-h-12 items-center gap-2 rounded-full border-[1.5px] border-line bg-surface px-4 text-small font-semibold transition-colors duration-200 hover:border-primary hover:text-primary" :disabled="loading" @click="fileInput?.click()">
        <Camera class="size-5" aria-hidden="true" /> {{ t('add.photo') }}
      </button>
      <input ref="fileInput" type="file" accept="image/*" capture="environment" class="hidden" @change="pickPhoto" />
      <button type="button" class="press inline-flex min-h-12 items-center gap-2 rounded-full border-[1.5px] border-dashed border-line px-4 text-small font-semibold text-muted transition-colors duration-200 hover:border-primary hover:text-primary" :aria-expanded="voiceNote" @click="voiceNote = !voiceNote">
        <Mic class="size-5" aria-hidden="true" /> {{ t('add.voice') }}
      </button>
    </div>
    <p v-if="voiceNote" class="mx-fade mt-2 text-small text-muted">{{ t('core.voice_note') }}</p>

    <div class="stagger no-scrollbar -mx-5 mt-5 flex gap-2 overflow-x-auto px-5 pb-1">
      <Chip v-for="k in tpl" :key="k" tone="soft" :disabled="loading" @click="insert(k)">+ {{ t(chipLabel[k]) }}</Chip>
    </div>

    <!-- ошибка: словами и с выходом -->
    <div v-if="error" role="alert" class="mx-rise mt-5 rounded-tile bg-surface shadow-soft p-4">
      <p class="text-small font-medium text-coral-ink">{{ error === 'agent' ? t('add.agent_down') : t('error.network') }}</p>
    </div>

    <RouterLink to="/app/tasks/new" class="press mt-6 inline-flex min-h-12 items-center text-body font-semibold text-indigo underline underline-offset-4">
      {{ t('add.manual') }}
    </RouterLink>

    <BottomBar v-if="!tgMain">
      <Button block :loading="loading" :disabled="!canSend" @click="submit">{{ mainText }}</Button>
    </BottomBar>
  </div>
</template>
