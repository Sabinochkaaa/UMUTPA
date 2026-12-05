<script setup lang="ts">
// Сертификат волонтёра: печать в PDF из браузера, QR ведёт на эту же страницу — проверка подлинности.
import { onMounted, ref } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import QRCode from 'qrcode'
import { Award, Check, Link2, Printer, ShieldAlert, ShieldCheck } from 'lucide-vue-next'
import { careApi, type Certificate } from '../api/pro'
import Button from '../components/ui/Button.vue'
import { d } from '../components/pro/ui'
import LangSwitch from '../components/auth/LangSwitch.vue'
import { copyText } from '../components/people/share'

const { t } = useI18n()
const route = useRoute()
const code = String(route.params.code ?? '').toUpperCase()
const cert = ref<Certificate | null>(null)
const missing = ref(false)
const qr = ref('')
const print = () => window.print()
const shared = ref(false)
async function share() {
  const url = `${location.origin}/cert/${code}`
  if (navigator.share) {
    try { await navigator.share({ title: t('pro.cert_heading'), url }); return } catch { /* отменили — копируем */ }
  }
  await copyText(url)
  shared.value = true
}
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
    <div class="mx-auto mb-6 flex max-w-4xl items-center justify-between gap-3 print:hidden">
      <RouterLink to="/" class="flex items-center gap-2 text-h3 font-bold"><img src="/app-icon-192.png" alt="" class="size-9 rounded-xl" /> Umutpa</RouterLink>
      <LangSwitch compact />
    </div>
    <div v-if="missing" class="mx-rise mx-auto max-w-md rounded-card bg-surface p-6 text-center shadow-soft">
      <ShieldAlert class="mx-auto size-10 text-coral-ink" aria-hidden="true" />
      <p class="mt-3 text-h3">{{ t('pro.cert_missing') }}</p>
    </div>
    <template v-else-if="cert">
      <article class="cert mx-rise relative mx-auto max-w-4xl overflow-hidden rounded-card bg-surface p-3 shadow-soft print:max-w-none print:rounded-none print:shadow-none sm:p-4">
        <div class="cert-frame relative rounded-[22px] px-6 py-10 sm:px-14 sm:py-12">
          <span class="corner left-3 top-3" aria-hidden="true" /><span class="corner right-3 top-3 rotate-90" aria-hidden="true" />
          <span class="corner right-3 bottom-3 rotate-180" aria-hidden="true" /><span class="corner bottom-3 left-3 -rotate-90" aria-hidden="true" />
          <div class="flex items-center justify-between gap-4">
            <div class="flex items-center gap-2 text-h3 font-bold"><img src="/app-icon-192.png" alt="" class="size-9 rounded-xl" /> Umutpa</div>
            <span class="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-caption font-semibold" :class="cert.valid ? 'bg-lime text-lime-ink' : 'bg-coral text-coral-ink'">
              <component :is="cert.valid ? ShieldCheck : ShieldAlert" class="size-4" aria-hidden="true" />
              {{ cert.valid ? t('pro.cert_valid') : t('pro.cert_revoked') }}
            </span>
          </div>
          <div class="mt-8 text-center">
            <div class="seal mx-bounce mx-auto grid size-24 place-items-center rounded-full text-on-primary [--d:250ms]">
              <div class="text-center leading-none"><Award class="mx-auto size-7" aria-hidden="true" /><p v-count="cert.days" class="mt-1 text-h3 font-bold tabular">{{ cert.days }}</p></div>
            </div>
            <p class="mt-6 text-caption font-semibold tracking-[0.3em] text-primary uppercase">{{ t('pro.cert_heading') }}</p>
            <p class="mt-3 text-small text-muted">{{ t('pro.cert_awarded') }}</p>
            <h1 class="cert-name mx-auto mt-2 max-w-2xl pb-3 text-[2.25rem] leading-tight font-bold tracking-[-0.02em] sm:text-[3rem]">{{ cert.volunteer_name }}</h1>
            <p class="mx-auto mt-5 max-w-xl text-body text-muted">{{ t('pro.cert_body', { days: cert.days, from: d(cert.period_start), to: d(cert.period_end) }) }}</p>
          </div>
          <div class="mt-10 grid gap-8 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
            <div>
              <p class="border-b border-ink/30 pb-1 text-body font-semibold">{{ cert.clinic_name }}</p>
              <p class="mt-1 text-caption text-muted">{{ t('pro.cert_verified_by') }}</p>
            </div>
            <div>
              <p class="border-b border-ink/30 pb-1 text-body font-semibold">{{ d(cert.issued_at) }}</p>
              <p class="mt-1 text-caption text-muted">{{ t('pro.cert_date') }} · {{ t('pro.cert_code') }} <span class="font-mono font-semibold text-ink">{{ cert.code }}</span></p>
            </div>
            <figure class="justify-self-center text-center sm:justify-self-end">
              <img v-if="qr" :src="qr" alt="" class="size-28 rounded-xl" />
              <figcaption class="mt-1 max-w-28 text-[11px] leading-tight text-muted">{{ t('pro.cert_check') }}</figcaption>
            </figure>
          </div>
        </div>
      </article>
      <div class="mx-rise mx-auto mt-6 flex max-w-4xl flex-wrap justify-center gap-3 [--d:200ms] print:hidden">
        <Button @click="print"><Printer class="size-5" aria-hidden="true" /> {{ t('pro.cert_print') }}</Button>
        <Button variant="secondary" @click="share"><component :is="shared ? Check : Link2" class="size-5" aria-hidden="true" /> {{ shared ? t('common.copied') : t('pro.cert_share') }}</Button>
      </div>
    </template>
  </div>
</template>

<style scoped>
.cert-frame {
  border: 2px solid color-mix(in oklab, var(--color-primary) 35%, transparent);
  background:
    radial-gradient(120% 80% at 50% 0%, color-mix(in oklab, var(--color-primary) 7%, transparent), transparent 60%),
    radial-gradient(80% 60% at 100% 100%, color-mix(in oklab, var(--color-lime) 55%, transparent), transparent 60%);
}
.corner {
  position: absolute; width: 34px; height: 34px;
  border-top: 3px solid var(--color-primary); border-left: 3px solid var(--color-primary); border-top-left-radius: 14px;
}
.seal {
  background: conic-gradient(from 210deg, var(--color-primary), var(--color-primary-2), var(--color-primary));
  box-shadow: 0 0 0 6px var(--color-indigo-soft), 0 12px 30px -10px var(--color-primary);
}
.cert-name { background-image: linear-gradient(90deg, transparent, var(--color-line), transparent); background-size: 100% 1px; background-repeat: no-repeat; background-position: bottom; }
@media print {
  @page { size: A4 landscape; margin: 10mm; }
  .seal { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  .cert-frame, .corner { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
}
</style>
