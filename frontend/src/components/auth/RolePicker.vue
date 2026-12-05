<script setup lang="ts">
// «Кем вы приходитесь»: дочь, сын, внук или «Другое» — тогда своё слово в поле ввода.
import { computed, nextTick, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import Chip from '../ui/Chip.vue'

const props = defineProps<{ legend: string; invalid?: boolean }>()
const model = defineModel<string>({ default: '' })
const { t } = useI18n()

const ROLES = ['daughter', 'son', 'grandchild'] as const
const known = (v: string) => (ROLES as readonly string[]).includes(v)

const picked = ref<string>(model.value ? (known(model.value) ? model.value : 'other') : '')
const custom = ref(model.value && !known(model.value) ? model.value : '')
const input = ref<HTMLInputElement | null>(null)

watch([picked, custom], () => {
  model.value = picked.value === 'other' ? custom.value.trim().slice(0, 40) : picked.value
})

async function choose(r: string) {
  picked.value = r
  if (r === 'other') {
    await nextTick()
    input.value?.focus()
  }
}
const showError = computed(() => props.invalid && !model.value)
</script>

<template>
  <fieldset>
    <legend class="mb-2 text-body font-semibold">{{ legend }}</legend>
    <div class="flex flex-wrap gap-2">
      <Chip v-for="r in ROLES" :key="r" :active="picked === r" @click="choose(r)">{{ t(`link.roles.${r}`) }}</Chip>
      <Chip :active="picked === 'other'" @click="choose('other')">{{ t('link.roles.other') }}</Chip>
    </div>
    <div v-if="picked === 'other'" class="mx-rise mt-3">
      <label for="role-custom" class="sr-only">{{ t('auth.role_custom') }}</label>
      <input id="role-custom" ref="input" v-model="custom" type="text" maxlength="40" autocomplete="off"
        :placeholder="t('auth.role_custom')"
        class="h-14 w-full rounded-full border-[1.5px] bg-surface-2 px-5 text-ink placeholder:text-muted field-focus focus:outline-none focus-visible:border-indigo"
        :class="showError ? 'border-coral-ink' : 'border-transparent'" />
    </div>
    <p v-if="showError" class="mt-2 text-small font-medium text-coral-ink">{{ t('more.required') }}</p>
  </fieldset>
</template>
