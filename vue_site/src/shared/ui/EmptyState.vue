<template>
  <div class="tt-state tt-state--empty">
    <p class="tt-state__title">{{ message || title }}</p>
    <p v-if="description" class="tt-state__desc">{{ description }}</p>
    <slot />
  </div>
</template>

<script setup>
/* eslint-env vue/setup-compiler-macros */
defineProps({
  title: {
    type: String,
    default: 'Ничего не найдено'
  },
  message: {
    type: String,
    default: ''
  },
  description: {
    type: String,
    default: ''
  }
})
</script>

<style scoped src="./EmptyState.css"></style>
