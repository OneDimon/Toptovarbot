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

<script>
export default {
  name: 'ErrorState',
  props: {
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
  },
  emits: ['retry']
}
</script>

<style scoped>
.tt-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 24px 16px;
  text-align: center;
  border: 1px solid #fecaca;
  border-radius: 12px;
  background: #fef2f2;
}

.tt-state__title {
  margin: 0 0 6px;
  font-size: 16px;
  font-weight: 600;
  color: #991b1b;
}

.tt-state__desc {
  margin: 0 0 14px;
  font-size: 14px;
  color: #b91c1c;
}

.tt-retry-btn {
  padding: 8px 16px;
  border: none;
  border-radius: 8px;
  background: #dc2626;
  color: #ffffff;
  font-size: 14px;
  font-weight: 500;
  cursor: pointer;
}

.tt-retry-btn:hover {
  background: #b91c1c;
}
</style>
