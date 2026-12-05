<script setup lang="ts">
// Нижняя панель главного действия на вложенных экранах (вне Telegram: там действие в MainButton).
// Под большим пальцем, с безопасной зоной; на компьютере прилипает к низу центральной колонки.
</script>

<template>
  <div class="safe-b pointer-events-none fixed inset-x-0 bottom-0 z-20 lg:sticky lg:mt-6">
    <div class="pointer-events-auto mx-auto w-full max-w-2xl bg-gradient-to-t from-canvas from-70% to-transparent px-5 pt-6 pb-3 lg:max-w-none lg:px-0 lg:pb-6">
      <slot />
    </div>
  </div>
</template>
