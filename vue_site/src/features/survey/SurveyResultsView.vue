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
import { useSurveyResults } from './useSurveyResults'

const { results, loading, error } = useSurveyResults()
</script>
