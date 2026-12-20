<template>
  <section class="seller-verification">
    <h1>QR-верификация продавца</h1>

    <LoadingState v-if="loading" message="Загружаем статус верификации…" />
    <template v-else>
      <div v-if="task" class="status-card">
        <p>Статус: <strong>{{ task.status }}</strong></p>
        <p v-if="task.qr_token">Токен: <code>{{ task.qr_token }}</code></p>
        <p v-if="task.qr_link">
          Ссылка для проверяющего: <code>{{ fullLink }}</code>
        </p>
        <p v-if="task.expires_at">Действует до: {{ task.expires_at }}</p>
      </div>
      <p v-else>Заявка на QR-верификацию ещё не создавалась.</p>

      <button type="button" :disabled="requesting" @click="requestQr">
        {{ requesting ? 'Создаём…' : 'Запросить QR-верификацию' }}
      </button>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
    </template>
  </section>
</template>

<script setup>
import LoadingState from '../../shared/ui/LoadingState.vue'
import { useSellerVerification } from './useSellerVerification'

const { task, loading, requesting, error, fullLink, requestQr } = useSellerVerification()
</script>

<style scoped src="./SellerVerificationView.css"></style>
