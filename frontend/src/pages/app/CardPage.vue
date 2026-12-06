<script setup lang="ts">
// 4.11 Карточка «Кто это?»: фото, имя, кем приходится, фраза (агент предлагает), голос, удаление.
import { computed, nextTick, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { Camera, Sparkles, Trash2 } from 'lucide-vue-next'
import { api, ApiError } from '../../api'
import type { Card } from '../../api/types'
import { useSession } from '../../stores/session'
import { confirmDialog, haptic, useMainButton } from '../../composables/useTelegram'
import Button from '../../components/ui/Button.vue'
import Chip from '../../components/ui/Chip.vue'
import ErrorText from '../../components/ui/ErrorText.vue'
import Skeleton from '../../components/ui/Skeleton.vue'
import BackHeader from '../../components/people/BackHeader.vue'
import PersonPhoto from '../../components/people/PersonPhoto.vue'
import VoiceRecorder from '../../components/people/VoiceRecorder.vue'
import CircleRecorder from '../../components/people/CircleRecorder.vue'
import { shrinkImage } from '../../components/people/share'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()

const RELATIONS = ['daughter', 'son', 'granddaughter', 'grandson', 'husband', 'wife', 'sister', 'brother', 'neighbor', 'friend', 'doctor', 'other']
// в казахском «внук» и «внучка» — одно слово «Немересі»: показываем один чип
const relations = computed(() => RELATIONS.filter((r, i) => RELATIONS.findIndex((x) => t(`relation.${x}`) === t(`relation.${r}`)) === i))
const relActive = (r: string) => !!relation.value && t(`relation.${relation.value}`) === t(`relation.${r}`)
const id = computed(() => (route.params.id ? Number(route.params.id) : null))
const isNew = computed(() => id.value === null)
const session = useSession()

const card = ref<Card | null>(null)
const loading = ref(!isNew.value)
const missing = ref(false)
const loadError = ref<string | null>(null)

const name = ref('')
const relation = ref('')
const about = ref('')
const phrase = ref('')
const photoUrl = ref<string | null>(null)
const voice = ref<Blob | null>(null)

// видео-кружок: загружается сразу, отдельно от формы (как и запись через бота)
const videoBusy = ref(false)
const videoError = ref<string | null>(null)
const videoSaved = ref(false)
const circle = ref<InstanceType<typeof CircleRecorder> | null>(null)
const circleSection = ref<HTMLElement | null>(null)
const mine = computed(() => !!card.value?.relative_id && card.value.relative_id === session.family?.me.id)
async function onVideo(file: Blob) {
  if (!card.value) return
  if (file.size > 10_000_000) { videoError.value = t('card.video_bad'); haptic.error(); return }
  videoBusy.value = true
  videoError.value = null
  videoSaved.value = false
  try {
    card.value = await api.cardVideo(card.value.id, file)
    circle.value?.reset()
    videoSaved.value = true
    haptic.success()
  } catch (err) {
    haptic.error()
    videoError.value = err instanceof ApiError && (err.status === 415 || err.status === 413) ? t('card.video_bad') : t('error.save')
  } finally {
    videoBusy.value = false
  }
}
async function dropVideo() {
  if (!card.value) return
  videoBusy.value = true
  try {
    card.value = await api.deleteCardVideo(card.value.id)
  } catch {
    videoError.value = t('error.save')
  } finally {
    videoBusy.value = false
  }
}

const photoBusy = ref(false)
const photoError = ref<string | null>(null)
const suggesting = ref(false)
const suggestError = ref<string | null>(null)
const saving = ref(false)
const saveError = ref<string | null>(null)
const tried = ref(false)

async function load() {
  if (isNew.value) return
  loading.value = true
  loadError.value = null
  try {
    const c = (await api.cards()).find((x) => x.id === id.value)
    if (!c) { missing.value = true; return }
    card.value = c
    name.value = c.name
    relation.value = c.relation
    phrase.value = c.phrase
    photoUrl.value = c.photo_url
  } catch {
    loadError.value = t('more.load_error')
  } finally {
    loading.value = false
  }
  // «Записать кружок» с главной: сразу к камере
  if (route.query.rec && card.value) {
    await nextTick()
    circleSection.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
}
onMounted(load)

const fileInput = ref<HTMLInputElement | null>(null)
async function onPhoto(e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0]
  ;(e.target as HTMLInputElement).value = ''
  if (!f) return
  photoBusy.value = true
  photoError.value = null
  try {
    const { url } = await api.uploadPhoto(await shrinkImage(f))
    photoUrl.value = url
  } catch {
    photoError.value = t('more.photo_error')
    haptic.error()
  } finally {
    photoBusy.value = false
  }
}

async function suggest() {
  suggestError.value = null
  if (!name.value.trim() || !relation.value) { suggestError.value = t('more.suggest_need'); return }
  suggesting.value = true
  try {
    const r = await api.suggestCardPhrase({ name: name.value.trim(), relation: relation.value, about: about.value.trim() })
    phrase.value = r.phrase
    haptic.success()
  } catch {
    suggestError.value = t('error.agent')
    haptic.error()
  } finally {
    suggesting.value = false
  }
}

const canSave = computed(() => !!name.value.trim() && !saving.value && !photoBusy.value)
async function save() {
  tried.value = true
  if (!name.value.trim()) { haptic.error(); return }
  if (saving.value) return
  saving.value = true
  saveError.value = null
  try {
    const body = { name: name.value.trim(), relation: relation.value || 'other', phrase: phrase.value.trim() || name.value.trim(), photo_url: photoUrl.value }
    const c = isNew.value ? await api.createCard(body) : await api.patchCard(id.value!, body)
    if (voice.value) await api.cardVoice(c.id, voice.value)
    haptic.success()
    router.replace('/app/people')
  } catch (e) {
    haptic.error()
    saveError.value = e instanceof ApiError && e.status === 0 ? t('error.network') : t('error.save')
  } finally {
    saving.value = false
  }
}

async function remove() {
  if (!card.value) return
  if (!(await confirmDialog(t('more.delete_card_confirm', { name: card.value.name })))) return
  try {
    await api.deleteCard(card.value.id)
    haptic.success()
    router.replace('/app/people')
  } catch {
    haptic.error()
    saveError.value = t('error.save')
  }
}

const usesTg = useMainButton({ text: computed(() => t('common.save')), onClick: save, loading: saving, disabled: computed(() => !canSave.value) })
</script>

<template>
  <div class="mx-auto max-w-2xl px-5 pt-6 lg:mx-0 lg:max-w-none lg:px-0 lg:pt-0">
    <BackHeader :title="isNew ? t('more.new_card') : card?.name ?? t('nav.people')" fallback="/app/people" />

    <Skeleton v-if="loading" :rows="3" h="h-40" />

    <div v-else-if="missing || loadError" class="rounded-card bg-surface shadow-soft p-5">
      <ErrorText :text="missing ? t('more.card_missing') : loadError" />
      <Button class="mt-4" variant="secondary" @click="missing ? router.replace('/app/people') : load()">
        {{ missing ? t('nav.people') : t('common.retry') }}
      </Button>
    </div>

    <form v-else class="stagger space-y-4" novalidate @submit.prevent="save">
      <!-- фото -->
      <section class="flex items-center gap-4 rounded-card bg-surface shadow-soft p-5">
        <div class="w-28 shrink-0"><PersonPhoto :src="photoUrl" :name="name" /></div>
        <div class="min-w-0 flex-1">
          <h2 class="text-body font-semibold">{{ t('card.photo') }}</h2>
          <input ref="fileInput" type="file" accept="image/*" class="sr-only" tabindex="-1" aria-hidden="true" @change="onPhoto" />
          <Button class="mt-2" variant="secondary" size="sm" :loading="photoBusy" @click="fileInput?.click()">
            <Camera class="size-5" /> {{ photoUrl ? t('more.photo_change') : t('card.upload') }}
          </Button>
          <ErrorText :text="photoError" />
        </div>
      </section>

      <!-- имя и кем приходится -->
      <section class="rounded-card bg-surface shadow-soft p-5">
        <label for="card-name" class="block text-body font-semibold">{{ t('card.name') }}</label>
        <input id="card-name" v-model="name" type="text" autocomplete="off" :placeholder="t('ph.relative_name')"
          class="mt-2 h-14 w-full rounded-full border-[1.5px] bg-surface-2 px-5 text-ink placeholder:text-muted field-focus focus:outline-none focus-visible:border-indigo"
          :class="tried && !name.trim() ? 'border-coral-ink' : 'border-transparent'" />
        <p v-if="tried && !name.trim()" class="mt-2 text-small font-medium text-coral-ink">{{ t('more.required') }}</p>

        <fieldset class="mt-5">
          <legend class="mb-2 text-body font-semibold">{{ t('card.relation') }}</legend>
          <div class="flex flex-wrap gap-2">
            <Chip v-for="r in relations" :key="r" :active="relActive(r)" @click="relation = r">{{ t(`relation.${r}`) }}</Chip>
          </div>
        </fieldset>
      </section>

      <!-- фраза -->
      <section class="rounded-card bg-surface shadow-soft p-5">
        <label for="card-about" class="block text-body font-semibold">{{ t('more.about') }}</label>
        <input id="card-about" v-model="about" type="text" autocomplete="off" :placeholder="t('more.about_ph')"
          class="mt-2 h-14 w-full rounded-full border-[1.5px] border-transparent bg-surface-2 px-5 text-ink placeholder:text-muted field-focus focus:outline-none focus-visible:border-indigo" />

        <div class="mt-5 flex flex-wrap items-center justify-between gap-2">
          <label for="card-phrase" class="text-body font-semibold">{{ t('card.phrase') }}</label>
          <button type="button" class="press inline-flex min-h-12 items-center gap-2 rounded-full bg-indigo-soft px-4 text-small font-semibold text-ink disabled:opacity-50" :disabled="suggesting" @click="suggest">
            <Sparkles class="size-5 text-indigo" :class="{ 'animate-pulse': suggesting }" aria-hidden="true" />
            {{ suggesting ? t('add.reading') : t('more.suggest') }}
          </button>
        </div>
        <textarea id="card-phrase" v-model="phrase" rows="3" :placeholder="t('more.phrase_ph')"
          class="mt-2 min-h-28 w-full resize-y rounded-tile border-[1.5px] border-transparent bg-surface-2 px-5 py-4 text-ink placeholder:text-muted field-focus focus:outline-none focus-visible:border-indigo" />
        <ErrorText :text="suggestError" />
      </section>

      <!-- голос -->
      <section class="rounded-card bg-surface shadow-soft p-5">
        <h2 class="mb-4 text-body font-semibold">{{ t('card.voice') }}</h2>
        <VoiceRecorder v-model="voice" :existing-url="card?.audio_url ?? null" />
        <p class="mt-4 border-t border-line pt-4 text-small text-muted">{{ t('card.bot_hint', { name: name.trim() || t('card.name') }) }}</p>
      </section>

      <!-- видео-кружок: запись прямо здесь, лицо и голос родственника -->
      <section v-if="!isNew && card" ref="circleSection" class="rounded-card bg-surface shadow-soft p-5" :class="route.query.rec ? 'ring-2 ring-primary' : ''">
        <h2 class="text-body font-semibold">{{ mine ? t('circle.mine_title', { name: session.family?.elder_name ?? '' }) : t('card.video') }}</h2>
        <p class="mt-1 mb-4 text-small text-muted">{{ mine ? t('circle.mine_text', { name: session.family?.elder_name ?? '' }) : t('card.video_hint', { name: session.family?.elder_name ?? '' }) }}</p>
        <CircleRecorder ref="circle" :existing-url="card.video_url ?? null" :poster="card.photo_url" :phrase="phrase || card.phrase" :busy="videoBusy"
          @save="onVideo" @remove="dropVideo" />
        <p v-if="videoSaved" class="mt-3 text-center text-small font-medium text-lime-ink" role="status">{{ t('circle.saved', { name: session.family?.elder_name ?? '' }) }}</p>
        <ErrorText :text="videoError" />
      </section>

      <ErrorText :text="saveError" />
      <Button v-if="!usesTg" type="submit" block :loading="saving" :disabled="photoBusy">{{ t('common.save') }}</Button>
      <Button v-if="!isNew" variant="danger" block @click="remove"><Trash2 class="size-5" /> {{ t('more.delete_card') }}</Button>
    </form>
  </div>
</template>
