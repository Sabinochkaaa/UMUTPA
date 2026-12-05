<script setup lang="ts">
// Голос озвучки семьи: 4 плитки (имя, женский/мужской), «Тыңдау» — образец фразы этим голосом.
// Выбор сохраняется сразу родителем (PATCH /api/family {voice}).
import { onBeforeUnmount } from 'vue'
import { useI18n } from 'vue-i18n'
import { Check, Loader2, Play, Square } from 'lucide-vue-next'
import type { Lang, Voice, VoiceId } from '../../api/types'
import { usePhrasePlayer } from '../app/usePhrasePlayer'
import { haptic } from '../../composables/useTelegram'

const props = defineProps<{ voices: Voice[]; modelValue: VoiceId; elderName: string; lang: Lang; saving?: VoiceId | null }>()
const emit = defineEmits<{ 'update:modelValue': [VoiceId] }>()
const { t } = useI18n()

// образец — на языке пожилого, как и все фразы напоминаний
const SAMPLE: Record<Lang, (n: string) => string> = {
  kk: (n) => `${n}, дәрі ішетін уақыт болды. Су да ішіп алыңыз.`,
  ru: (n) => `${n}, пора принять лекарство. И выпейте немного воды.`,
  tr: (n) => `${n}, ilaç saatiniz geldi. Biraz su da için.`,
  en: (n) => `${n}, it's time for your medicine. Have some water too.`,
}

// у каждой плитки свой плеер, чтобы видеть, какой голос сейчас звучит
const players = new Map<VoiceId, ReturnType<typeof usePhrasePlayer>>()
const player = (id: VoiceId) => {
  if (!players.has(id)) players.set(id, usePhrasePlayer())
  return players.get(id)!
}
function listen(id: VoiceId) {
  for (const [k, p] of players) if (k !== id && p.playing.value) p.stop()
  player(id).play(SAMPLE[props.lang](props.elderName), props.lang, null, id)
}
onBeforeUnmount(() => players.forEach((p) => p.stop()))

function pick(id: VoiceId) {
  if (id === props.modelValue) return
  haptic.select()
  emit('update:modelValue', id)
}
</script>

<template>
  <div role="radiogroup" :aria-label="t('family.voice')" class="grid grid-cols-1 gap-2 sm:grid-cols-2">
    <div
      v-for="v in voices" :key="v.id"
      class="flex items-center gap-3 rounded-tile border-[1.5px] p-3 transition-colors duration-150"
      :class="modelValue === v.id ? 'border-primary bg-indigo-soft' : 'border-transparent bg-surface-2'"
    >
      <button
        type="button" role="radio" :aria-checked="modelValue === v.id"
        class="press flex min-h-12 min-w-0 flex-1 items-center gap-3 text-left"
        @click="pick(v.id)"
      >
        <span
          class="grid size-11 shrink-0 place-items-center rounded-full text-body font-bold"
          :class="modelValue === v.id ? 'bg-primary text-on-primary' : 'bg-surface text-ink'"
          aria-hidden="true"
        >
          <Loader2 v-if="saving === v.id" class="size-5 animate-spin" />
          <Check v-else-if="modelValue === v.id" class="size-5" :stroke-width="2.5" />
          <template v-else>{{ v.name.charAt(0) }}</template>
        </span>
        <span class="min-w-0">
          <span class="block truncate text-body font-semibold text-ink">{{ v.name }}</span>
          <span class="block text-caption text-muted">{{ t(`family.voice_${v.gender}`) }}</span>
        </span>
      </button>
      <button
        type="button"
        class="press inline-flex h-11 shrink-0 items-center gap-1.5 rounded-full bg-surface px-3.5 text-small font-semibold text-ink"
        :aria-label="`${t('common.listen')}: ${v.name}`" :aria-pressed="player(v.id).playing.value"
        @click="listen(v.id)"
      >
        <Loader2 v-if="player(v.id).loading.value" class="size-4 animate-spin" aria-hidden="true" />
        <Square v-else-if="player(v.id).playing.value" class="size-4" aria-hidden="true" />
        <Play v-else class="size-4" aria-hidden="true" />
        {{ t('common.listen') }}
      </button>
    </div>
  </div>
</template>
