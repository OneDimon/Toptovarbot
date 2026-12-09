<template>
  <div class="survey-results">
    <h1>Результаты опроса</h1>
    <p v-if="loading">Загрузка...</p>
    <p v-if="error" class="error">{{ error }}</p>
    <div v-if="results">
      <h2>{{ results.survey.product_name }} ({{ results.survey.status }})</h2>
      <p>Ответов: {{ results.answered_count }} из {{ results.total_assignments }}</p>
      <ul>
        <li v-for="r in results.responses" :key="r.id">
          Продавец #{{ r.seller_id }} — {{ r.response_type }}
          <span v-if="r.price"> | Цена: {{ r.price }}</span>
          <span v-if="r.quantity"> | Кол-во: {{ r.quantity }}</span>
          <span v-if="r.wait_days"> | Ожидание: {{ r.wait_days }} дн.</span>
        </li>
      </ul>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { apiClient, normalizeApiError } from '../../shared/api/client'

const route = useRoute()
const results = ref(null)
const loading = ref(false)
const error = ref('')

async function loadResults() {
  const hash = route.query.hash
  const id = route.params.id
  if (!hash && !id) {
    error.value = 'Не указан идентификатор опроса'
    results.value = null
    return
  }
  loading.value = true
  error.value = ''
  try {
    const url = hash
      ? `/api/v1/surveys/by-hash/${encodeURIComponent(hash)}`
      : `/api/v1/surveys/${encodeURIComponent(id)}/results`
    const { data } = await apiClient.get(url)
    results.value = data
  } catch (e) {
    error.value = normalizeApiError(e).message || 'Ошибка загрузки результатов'
  } finally {
    loading.value = false
  }
}

onMounted(loadResults)
watch(() => [route.query.hash, route.params.id], loadResults)
</script>
