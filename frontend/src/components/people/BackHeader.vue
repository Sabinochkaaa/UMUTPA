<script setup lang="ts">
// Шапка вложенного экрана: стрелка «Назад» в браузере; в Telegram работает его BackButton.
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ArrowLeft } from 'lucide-vue-next'
import { inTelegram } from '../../composables/useTelegram'
import IconButton from '../ui/IconButton.vue'

const props = defineProps<{ title: string; fallback: string }>()
const router = useRouter()
const { t } = useI18n()
function back() {
  if (window.history.state?.back) router.back()
  else router.replace(props.fallback)
}
</script>

<template>
  <header class="mb-6 flex items-center gap-3">
    <IconButton v-if="!inTelegram" :label="t('common.back')" @click="back"><ArrowLeft class="size-[22px]" /></IconButton>
    <h1 class="min-w-0 flex-1 text-h1 break-words">{{ title }}</h1>
    <slot />
  </header>
</template>
