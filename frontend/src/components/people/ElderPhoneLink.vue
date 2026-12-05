<script setup lang="ts">
// Ссылка для телефона близкого: адрес, QR-код, «Скопировать ссылку». QR всегда чёрный на белом.
import { ref, watchEffect } from 'vue'
import { useI18n } from 'vue-i18n'
import QRCode from 'qrcode'
import { Check, Copy, ExternalLink } from 'lucide-vue-next'
import Button from '../ui/Button.vue'
import { copyText } from './share'
import { haptic } from '../../composables/useTelegram'

const props = defineProps<{ url: string }>()
const { t } = useI18n()
const qr = ref('')
const copied = ref(false)

watchEffect(async () => {
  qr.value = await QRCode.toDataURL(props.url, { margin: 1, width: 360, errorCorrectionLevel: 'M', color: { dark: '#111111', light: '#FFFFFF' } }).catch(() => '')
})

async function copy() {
  if (await copyText(props.url)) {
    copied.value = true
    haptic.success()
    setTimeout(() => (copied.value = false), 2000)
  }
}
</script>

<template>
  <div class="flex flex-col items-center gap-4 sm:flex-row sm:items-start">
    <div class="shrink-0 rounded-tile bg-white p-3">
      <img v-if="qr" :src="qr" :alt="t('family.qr')" width="168" height="168" class="size-42" />
      <div v-else class="animate-shimmer size-42 rounded-thumb bg-[#ECEBE6]" />
    </div>
    <div class="w-full min-w-0 flex-1 space-y-3">
      <p class="rounded-thumb bg-surface-2 px-4 py-3 font-mono text-small break-all text-ink">{{ url }}</p>
      <div class="flex flex-wrap gap-2">
        <Button variant="secondary" size="sm" @click="copy">
          <Check v-if="copied" class="size-5" /><Copy v-else class="size-5" />
          {{ copied ? t('common.copied') : t('action.copy_link') }}
        </Button>
        <a :href="url" target="_blank" rel="noopener" class="press inline-flex min-h-12 items-center gap-2 rounded-full px-4 text-small font-semibold text-indigo">
          <ExternalLink class="size-5" /> {{ t('more.open') }}
        </a>
      </div>
      <p v-if="copied" role="status" class="sr-only">{{ t('common.copied') }}</p>
    </div>
  </div>
</template>
