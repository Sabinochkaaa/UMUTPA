<script setup lang="ts">
// Блок фразы (indigo-soft): «Сәуле апа естиді: «…»» + Тыңдау / Өзгерту. Фраза — на языке пожилого.
import { onBeforeUnmount, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { Play, Square, Pencil, Loader2 } from 'lucide-vue-next'
import { usePhrasePlayer } from './usePhrasePlayer'

const phrase = defineModel<string>({ required: true })
const props = withDefaults(defineProps<{ name: string; lang: string; audioUrl?: string | null; editable?: boolean; label?: string }>(), { editable: true, audioUrl: null, label: undefined })
const { t } = useI18n()
const player = usePhrasePlayer()
onBeforeUnmount(player.stop)

const editing = ref(false)
const text = ref('')
function edit() { text.value = phrase.value; editing.value = true }
function apply() {
  const v = text.value.trim()
  if (v) phrase.value = v
  editing.value = false
}
</script>

<template>
  <div class="rounded-tile bg-indigo-soft p-4 text-ink">
    <p class="text-caption font-medium text-muted">{{ label ?? t('draft.hears', { name }) }}</p>
    <template v-if="!editing">
      <p class="mt-1 text-body font-medium break-words" :lang="lang">«{{ phrase }}»</p>
      <div class="mt-3 flex flex-wrap gap-2">
        <button type="button" class="press inline-flex h-12 items-center gap-2 rounded-full bg-surface px-4 text-small font-semibold" :aria-pressed="player.playing.value" @click="player.play(phrase, props.lang, audioUrl)">
          <Loader2 v-if="player.loading.value" class="size-4 animate-spin" aria-hidden="true" />
          <Square v-else-if="player.playing.value" class="size-4" aria-hidden="true" />
          <Play v-else class="size-4" aria-hidden="true" />
          {{ t('common.listen') }}
        </button>
        <button v-if="editable" type="button" class="press inline-flex h-12 items-center gap-2 rounded-full bg-surface px-4 text-small font-semibold" @click="edit">
          <Pencil class="size-4" aria-hidden="true" /> {{ t('common.edit') }}
        </button>
        <slot name="actions" />
      </div>
    </template>
    <template v-else>
      <textarea v-model="text" rows="3" :lang="lang" class="mt-2 w-full resize-y rounded-thumb border-[1.5px] border-line bg-surface p-3 text-body text-ink outline-none focus:border-indigo" />
      <div class="mt-2 flex flex-wrap gap-2">
        <button type="button" class="press h-12 rounded-full bg-primary px-5 text-small font-semibold text-on-primary" @click="apply">{{ t('common.save') }}</button>
        <button type="button" class="press h-12 rounded-full bg-surface px-5 text-small font-semibold" @click="editing = false">{{ t('common.cancel') }}</button>
      </div>
    </template>
  </div>
</template>
