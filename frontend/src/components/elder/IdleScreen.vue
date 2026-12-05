<script setup lang="ts">
// 3.2 Ожидание: часы, день недели и часть дня словами, что дальше, что уже сделано.
import { computed } from 'vue'
import { useClock } from '../../composables/elder/useClock'
import { Check, Clock, Phone, Pill, Users } from 'lucide-vue-next'
import { useElder } from '../../composables/elder/useElder'
import { localParts } from '../../lib/time'
import ElderLayout from './ElderLayout.vue'
import ElderButton from './ElderButton.vue'

defineEmits<{ check: []; who: []; sos: [] }>()
const { poll, tz, t, dateLine, hm } = useElder()
const now = useClock(5_000)
const clock = computed(() => localParts(now.value, tz.value).time)

// Не больше трёх последних строк: кнопки остаются на своих местах внизу
const rows = computed(() => {
  const p = poll.value
  if (!p) return []
  const done = p.done_today.map((d) => ({ kind: 'done' as const, text: t('elder.done_row', { task: d.title, time: hm(d.time) }).replace(/^✓\s*/, '') }))
  const snoozed = p.snoozed.map((s) => ({ kind: 'snoozed' as const, text: t('elder.snoozed_row', { task: s.title, time: hm(s.until) }) }))
  return [...snoozed, ...done.slice(-3)].slice(0, 3)
})
</script>

<template>
  <ElderLayout>
    <template #hero>
      <div class="flex items-start justify-between gap-4">
        <p class="shrink-0 text-elder-clock tabular tracking-[-0.03em]">{{ clock }}</p>
        <button
          type="button"
          class="press flex min-h-18 min-w-0 max-w-36 flex-1 items-center justify-center rounded-[1.5rem] bg-surface px-3 text-center text-[1.375rem] leading-6 font-bold text-coral-ink shadow-float"
          @click="$emit('sos')"
        >
          {{ t('elder.sos') }}
        </button>
      </div>
      <p class="mt-1 text-elder-body text-white/90">{{ dateLine(now, true) }}</p>
    </template>

    <section class="rounded-card bg-surface p-5 shadow-soft">
      <template v-if="poll?.next">
        <h2 class="text-elder-title tracking-[-0.02em]">{{ t('elder.rest') }}</h2>
        <p class="mt-2 text-elder-body">{{ t('elder.next', { time: poll.next.time, task: poll.next.title }) }}</p>
      </template>
      <h2 v-else class="text-elder-phrase font-bold">{{ t('elder.all_done') }}</h2>
    </section>

    <section v-if="rows.length" class="mt-5">
      <h3 class="text-elder-body text-muted">{{ t('elder.done_today') }}</h3>
      <ul class="mt-1 flex flex-col gap-1">
        <li v-for="(r, i) in rows" :key="i" class="flex items-start gap-3 text-elder-body" :class="rows.length > 2 && i === 0 ? '[@media(max-height:820px)]:hidden' : ''">
          <span
            class="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full text-ink"
            :class="r.kind === 'done' ? 'bg-lime' : 'bg-amber'"
            aria-hidden="true"
          >
            <component :is="r.kind === 'done' ? Check : Clock" :size="18" :stroke-width="3" />
          </span>
          <span class="min-w-0">{{ r.text }}</span>
        </li>
      </ul>
    </section>

    <template #actions>
      <ElderButton v-if="poll?.has_meds" :icon="Pill" @click="$emit('check')">{{ t('elder.check_med') }}</ElderButton>
      <div class="grid gap-4" :class="poll?.call ? 'grid-cols-2' : 'grid-cols-1'">
        <ElderButton :icon="Users" stack @click="$emit('who')">{{ t('elder.who') }}</ElderButton>
        <ElderButton v-if="poll?.call" :icon="Phone" stack :href="`tel:${poll.call.phone}`">{{ t('elder.call', { name: poll.call.name }) }}</ElderButton>
      </div>
    </template>
  </ElderLayout>
</template>
