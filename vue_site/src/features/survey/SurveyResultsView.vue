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
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()
const results = ref(null)
const loading = ref(false)
const error = ref('')

onMounted(async () => {
  loading.value = true
  try {
    const hash = route.query.hash
    const url = hash
      ? `/api/v1/surveys/by-hash/${encodeURIComponent(hash)}`
      : `/api/v1/surveys/${route.params.id}/results`
    const res = await fetch(url, { credentials: 'include' })
    const data = await res.json()
    if (!res.ok) throw new Error(data?.error?.message || 'Ошибка загрузки результатов')
    results.value = data
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
})
</script>
