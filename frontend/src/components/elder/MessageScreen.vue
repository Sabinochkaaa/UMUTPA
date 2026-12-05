<script setup lang="ts">
// Короткий ответ крупно: «Позже», «Дәрі ішілді ме?», «Көмек керек», «Бір сәт…».
// Кнопки — в слоте actions, на тех же местах, что и в «Ожидании».
import type { Component } from 'vue'
import ElderLayout from './ElderLayout.vue'

defineProps<{ title?: string; text?: string; icon?: string; lucide?: Component }>()
</script>

<template>
  <ElderLayout>
    <div class="mx-rise flex flex-1 flex-col justify-center rounded-card bg-surface p-6 shadow-soft my-2">
      <img v-if="icon" :src="`/icons/${icon}.webp`" alt="" width="96" height="96" class="size-24 select-none animate-pop" draggable="false" aria-hidden="true" />
      <component :is="lucide" v-else-if="lucide" :size="72" :stroke-width="2.5" aria-hidden="true" />
      <h1 v-if="title" class="mt-6 text-elder-title tracking-[-0.02em]">{{ title }}</h1>
      <p v-if="text" class="mt-4 whitespace-pre-line text-elder-phrase" role="status">{{ text }}</p>
      <slot />
    </div>
    <template v-if="$slots.actions" #actions>
      <slot name="actions" />
    </template>
  </ElderLayout>
</template>
