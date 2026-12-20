<template>
  <div class="tt-state tt-state--error" role="alert">
    <p class="tt-state__title">{{ title }}</p>
    <p class="tt-state__desc">{{ message }}</p>
    <button
      v-if="showRetry"
      type="button"
      class="tt-retry-btn"
      @click="$emit('retry')"
    >
      Повторить
    </button>
  </div>
</template>

<script setup>
/* eslint-env vue/setup-compiler-macros */
defineProps({
  title: {
    type: String,
    default: 'Произошла ошибка'
  },
  message: {
    type: String,
    default: 'Не удалось выполнить запрос. Попробуйте ещё раз.'
  },
  showRetry: {
    type: Boolean,
    default: true
  }
})

defineEmits(['retry'])
</script>

<style scoped src="./ErrorState.css"></style>
