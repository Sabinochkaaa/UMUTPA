<script setup lang="ts">
// Нет сети: полоса сверху error.network.
import { useOnline } from '@vueuse/core'
import { useI18n } from 'vue-i18n'
const online = useOnline()
const { t } = useI18n()
</script>

<template>
  <div v-if="!online" role="status" class="mx-fade safe-t sticky top-0 z-40 bg-coral px-5 py-2 text-center text-small font-semibold text-coral-ink">
    {{ t('error.network') }}
  </div>
</template>
