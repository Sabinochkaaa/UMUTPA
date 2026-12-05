<script setup lang="ts">
// Временный пароль показывается один раз: скопировать и передать сотруднику лично.
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { Copy, KeyRound, X } from 'lucide-vue-next'
import { copyText } from '../people/share'

const props = defineProps<{ name: string; login: string | null; password: string }>()
const emit = defineEmits<{ close: [] }>()
const { t } = useI18n()
const copied = ref(false)
async function copy() {
  await copyText(`${t('pro.login_label')}: ${props.login}\n${t('pro.password_label')}: ${props.password}\n${location.origin}/pro/login`)
  copied.value = true
}
</script>

<template>
  <div class="mx-pop rounded-card bg-lime p-5 text-ink" role="status">
    <div class="flex items-start gap-3">
      <KeyRound class="mt-0.5 size-5 shrink-0 text-lime-ink" aria-hidden="true" />
      <div class="min-w-0 flex-1">
        <p class="font-semibold">{{ t('pro.password_once', { name }) }}</p>
        <p class="mt-2 font-mono text-small">{{ t('pro.login_label') }}: <b>{{ login }}</b></p>
        <p class="font-mono text-small">{{ t('pro.password_label') }}: <b>{{ password }}</b></p>
        <button type="button" class="press mt-3 inline-flex items-center gap-1.5 text-small font-semibold text-lime-ink" @click="copy">
          <Copy class="size-4" aria-hidden="true" /> {{ copied ? t('common.copied') : t('common.copy') }}
        </button>
      </div>
      <button type="button" class="press grid size-8 place-items-center rounded-full hover:bg-white/50" :aria-label="t('common.close')" @click="emit('close')">
        <X class="size-4" aria-hidden="true" />
      </button>
    </div>
  </div>
</template>
