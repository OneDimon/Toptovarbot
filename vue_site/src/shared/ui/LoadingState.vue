<template>
  <div class="tt-state tt-state--loading" role="status" aria-live="polite">
    <div class="tt-spinner" aria-hidden="true"></div>
    <p class="tt-state__text">{{ message }}</p>
  </div>
</template>

<script>
export default {
  name: 'LoadingState',
  props: {
    message: {
      type: String,
      default: 'Загрузка...'
    }
  }
}
</script>

<style scoped>
.tt-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 32px 16px;
  text-align: center;
  color: #475569;
}

.tt-spinner {
  width: 32px;
  height: 32px;
  border: 3px solid #e2e8f0;
  border-top-color: #2563eb;
  border-radius: 50%;
  animation: tt-spin 0.8s linear infinite;
  margin-bottom: 12px;
}

.tt-state__text {
  margin: 0;
  font-size: 14px;
}

@keyframes tt-spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
