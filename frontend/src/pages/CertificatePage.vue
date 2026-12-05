<script setup lang="ts">
// Сертификат волонтёра: печать в PDF из браузера, QR ведёт на эту же страницу — проверка подлинности.
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import QRCode from 'qrcode'
import { Award, Printer, ShieldAlert, ShieldCheck } from 'lucide-vue-next'
import { careApi, type Certificate } from '../api/pro'
import Button from '../components/ui/Button.vue'
import { d } from '../components/pro/ui'

const { t } = useI18n()
const route = useRoute()
const code = String(route.params.code ?? '').toUpperCase()
const cert = ref<Certificate | null>(null)
const missing = ref(false)
const qr = ref('')
const print = () => window.print()
onMounted(async () => {
  try {
    cert.value = await careApi.certificate(code)
    qr.value = await QRCode.toDataURL(`${location.origin}/cert/${code}`, { margin: 1, width: 240 })
  } catch {
    missing.value = true
  }
})
</script>

<template>
  <div class="min-h-dvh bg-canvas px-4 py-8 print:bg-white print:p-0">
    <div v-if="missing" class="mx-auto max-w-md rounded-card bg-surface p-6 text-center shadow-soft">
      <ShieldAlert class="mx-auto size-10 text-coral-ink" aria-hidden="true" />
      <p class="mt-3 text-h3">{{ t('pro.cert_missing') }}</p>
    </div>
    <template v-else-if="cert">
      <article class="cert mx-auto max-w-3xl rounded-card bg-surface p-8 shadow-soft print:max-w-none print:rounded-none print:shadow-none sm:p-12">
        <div class="flex items-center justify-between gap-4">
          <div class="flex items-center gap-2 text-h3 font-bold"><img src="/app-icon-192.png" alt="" class="size-9 rounded-xl" /> Umutpa</div>
          <span class="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-caption font-semibold" :class="cert.valid ? 'bg-lime text-lime-ink' : 'bg-coral text-coral-ink'">
            <component :is="cert.valid ? ShieldCheck : ShieldAlert" class="size-4" aria-hidden="true" />
            {{ cert.valid ? t('pro.cert_valid') : t('pro.cert_revoked') }}
          </span>
        </div>
        <div class="mt-10 text-center">
          <Award class="mx-auto size-14 text-primary" aria-hidden="true" />
          <p class="mt-4 text-caption font-semibold tracking-[0.2em] text-muted uppercase">{{ t('pro.cert_heading') }}</p>
          <h1 class="mt-4 text-display">{{ cert.volunteer_name }}</h1>
          <p class="mx-auto mt-4 max-w-xl text-body text-muted">{{ t('pro.cert_body', { days: cert.days, from: d(cert.period_start), to: d(cert.period_end) }) }}</p>
          <p class="mt-6 text-h3">{{ cert.clinic_name }}</p>
        </div>
        <div class="mt-10 flex flex-wrap items-end justify-between gap-6 border-t border-line pt-6">
          <div class="text-small text-muted">
            <p>{{ t('pro.cert_issued', { date: d(cert.issued_at) }) }}</p>
            <p>{{ t('pro.cert_code') }}: <span class="font-mono font-semibold text-ink">{{ cert.code }}</span></p>
            <p class="mt-1 text-caption">{{ t('pro.cert_check') }}</p>
          </div>
          <img v-if="qr" :src="qr" alt="" class="size-32" />
        </div>
      </article>
      <div class="mx-auto mt-6 flex max-w-3xl justify-center print:hidden">
        <Button @click="print"><Printer class="size-5" aria-hidden="true" /> {{ t('pro.cert_print') }}</Button>
      </div>
    </template>
  </div>
</template>
