<script setup lang="ts">
// 3D-иконки Microsoft Fluent Emoji (MIT), WebP 192 px.
import type { TaskIcon } from '../../api/types'
withDefaults(defineProps<{ icon: TaskIcon | string; size?: number }>(), { size: 56 })
</script>

<template>
  <img :src="`/icons/${icon}.webp`" alt="" aria-hidden="true" :width="size" :height="size" class="shrink-0 select-none" draggable="false" loading="lazy" decoding="async" />
</template>
