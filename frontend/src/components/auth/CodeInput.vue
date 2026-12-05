<script setup lang="ts">
// Код семьи: 6 символов, 56 px, буквы с разрядкой. Кириллица-двойник (К, М, Р…) переводится в латиницу,
// регистр поднимается в значении, а не через CSS.
const model = defineModel<string>({ required: true })
defineProps<{ label: string; invalid?: boolean; id?: string }>()
const emit = defineEmits<{ enter: [] }>()

const twins: Record<string, string> = { А: 'A', В: 'B', Е: 'E', К: 'K', М: 'M', Н: 'H', О: 'O', Р: 'P', С: 'C', Т: 'T', Х: 'X', У: 'Y', Қ: 'Q' }
function onInput(e: Event) {
  const el = e.target as HTMLInputElement
  const v = el.value.toUpperCase().split('').map((c) => twins[c] ?? c).join('').replace(/[^A-Z0-9]/g, '').slice(0, 6)
  model.value = v
  if (el.value !== v) el.value = v
  // только вид: поле мягко «пружинит» на каждый введённый символ
  el.classList.remove('code-pop')
  void el.offsetWidth
  el.classList.add('code-pop')
}
</script>

<template>
  <label :for="id ?? 'family-code'" class="mb-2 block text-small font-semibold">{{ label }}</label>
  <input
    :id="id ?? 'family-code'"
    :value="model"
    type="text" inputmode="text" autocomplete="one-time-code" autocapitalize="characters" autocorrect="off" spellcheck="false"
    maxlength="6" placeholder="7K2Q9M"
    :aria-invalid="invalid || undefined"
    class="tabular h-14 w-full rounded-full border-[1.5px] bg-surface px-6 text-center font-mono text-[22px] font-bold tracking-[0.4em] text-ink placeholder:text-muted/50 field-focus transition-[border-color,box-shadow] duration-200 ease-soft focus:outline-none focus-visible:border-indigo"
    :class="invalid ? 'border-coral-ink' : model.length === 6 ? 'border-primary shadow-[0_0_0_4px_rgb(91_95_239/0.14)]' : 'border-line shadow-soft'"
    @input="onInput"
    @keydown.enter="emit('enter')"
  />
</template>
