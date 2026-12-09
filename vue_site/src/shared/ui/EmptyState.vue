<template>
  <div class="tt-state tt-state--empty">
    <p class="tt-state__title">{{ message || title }}</p>
    <p v-if="description" class="tt-state__desc">{{ description }}</p>
    <slot />
  </div>
</template>

<script>
export default {
  name: 'EmptyState',
  props: {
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
  border: 1px dashed #cbd5e1;
  border-radius: 12px;
  background: #f8fafc;
}

.tt-state__title {
  margin: 0 0 6px;
  font-size: 16px;
  font-weight: 600;
  color: #0f172a;
}

.tt-state__desc {
  margin: 0;
  font-size: 14px;
  color: #64748b;
}
</style>
