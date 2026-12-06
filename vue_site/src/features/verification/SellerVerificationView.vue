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
import { computed, onMounted, ref } from 'vue'
import { apiClient } from '../../shared/api/client'
import LoadingState from '../../shared/ui/LoadingState.vue'

const task = ref(null)
const loading = ref(true)
const requesting = ref(false)
const error = ref('')

const fullLink = computed(() => (task.value?.qr_link ? `${window.location.origin}${task.value.qr_link}` : ''))

async function loadMy() {
  loading.value = true
  try {
    const { data } = await apiClient.get('/api/v1/verification/my')
    task.value = data
  } catch (_) {
    task.value = null
  } finally {
    loading.value = false
  }
}

async function requestQr() {
  requesting.value = true
  error.value = ''
  try {
    const { data } = await apiClient.post('/api/v1/verification/request')
    task.value = data
  } catch (err) {
    error.value = err.normalized?.message || 'Не удалось запросить QR-верификацию.'
  } finally {
    requesting.value = false
  }
}

onMounted(loadMy)
</script>

<style scoped>
.seller-verification { max-width: 720px; margin: 0 auto; padding: 16px; display: grid; gap: 14px; }
.status-card { padding: 12px; border: 1px solid #cbd5e1; border-radius: 10px; display: grid; gap: 6px; }
.error { color: #b91c1c; }
</style>
