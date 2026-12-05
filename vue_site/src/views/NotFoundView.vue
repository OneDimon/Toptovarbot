<template>
  <section class="tt-card tt-not-found">
    <h1 class="tt-code">404</h1>
    <p class="tt-title">Страница не найдена</p>
    <p class="tt-desc">Проверьте адрес или вернитесь на главную.</p>
    <router-link to="/" class="tt-btn">На главную</router-link>
  </section>
</template>

<script>
export default {
  name: 'NotFoundView'
}
</script>

<style scoped>
.tt-card {
  max-width: 420px;
  margin: 48px auto;
  padding: 32px 24px;
  text-align: center;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 16px;
}

.tt-code {
  margin: 0 0 8px;
  font-size: 48px;
  font-weight: 800;
  color: #2563eb;
}

.tt-title {
  margin: 0 0 6px;
  font-size: 18px;
  font-weight: 600;
}

.tt-desc {
  margin: 0 0 20px;
  font-size: 14px;
  color: #64748b;
}

.tt-btn {
  display: inline-flex;
  padding: 10px 18px;
  border-radius: 10px;
  background: #2563eb;
  color: #ffffff;
  font-size: 14px;
  font-weight: 600;
  text-decoration: none;
}
</style>
