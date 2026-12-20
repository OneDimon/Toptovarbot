<template>
  <div class="tt-state tt-state--loading" role="status" aria-live="polite">
    <div class="tt-spinner" aria-hidden="true"></div>
    <p class="tt-state__text">{{ message }}</p>
  </div>
</template>

<script setup>
/* eslint-env vue/setup-compiler-macros */
defineProps({
  message: {
    type: String,
    default: 'Загрузка...'
  }
})
</script>

<style scoped src="./LoadingState.css"></style>
