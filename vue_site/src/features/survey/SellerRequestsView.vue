<template>
  <div class="seller-requests">
    <h1>Заявки продавца</h1>
    <p v-if="loading">Загрузка...</p>
    <p v-if="error" class="error">{{ error }}</p>
    <div v-for="item in requests" :key="item.assignment_id" class="request-card">
      <h3>{{ item.product_name }}</h3>
      <p>Статус: {{ item.status }}</p>
      <div class="response-controls">
        <select v-model="drafts[item.assignment_id].response_type">
          <option value="in_stock">Есть</option>
          <option value="out_of_stock">Нет</option>
          <option value="similar">Похожий товар</option>
          <option value="waiting">Ожидаю</option>
        </select>
        <template v-if="drafts[item.assignment_id].response_type === 'in_stock'">
          <input v-model.number="drafts[item.assignment_id].price" type="number" placeholder="Цена" />
          <input v-model.number="drafts[item.assignment_id].quantity" type="number" placeholder="Количество" />
          <input v-model="drafts[item.assignment_id].photo_url" type="url" placeholder="Фото URL" />
        </template>
        <template v-else-if="drafts[item.assignment_id].response_type === 'waiting'">
          <select v-model.number="drafts[item.assignment_id].wait_days">
            <option :value="1">1 день</option>
            <option :value="3">3 дня</option>
            <option :value="5">5 дней</option>
            <option :value="7">7 дней</option>
          </select>
        </template>
        <template v-else-if="drafts[item.assignment_id].response_type === 'similar'">
          <input v-model="drafts[item.assignment_id].analog_name" type="text" placeholder="Название аналога" />
          <input v-model.number="drafts[item.assignment_id].analog_price" type="number" placeholder="Цена аналога" />
        </template>
        <button @click="submitResponse(item.assignment_id)">Ответить</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'

const requests = ref([])
const drafts = reactive({})
const loading = ref(false)
const error = ref('')

async function loadRequests() {
  loading.value = true
  error.value = ''
  try {
    const res = await fetch('/api/v1/surveys/seller/requests', { credentials: 'include' })
    const data = await res.json()
    if (!res.ok) throw new Error(data?.error?.message || 'Ошибка загрузки')
    requests.value = data
    for (const item of data) {
      if (!drafts[item.assignment_id]) {
        drafts[item.assignment_id] = {
          response_type: 'in_stock',
          price: null,
          quantity: 1,
          photo_url: '',
          wait_days: 1,
          analog_name: '',
          analog_price: null
        }
      }
    }
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

async function submitResponse(assignmentId) {
  const d = drafts[assignmentId]
  const payload = { response_type: d.response_type }
  if (d.response_type === 'in_stock') {
    payload.price = d.price
    payload.quantity = d.quantity
    payload.photo_url = d.photo_url || null
  } else if (d.response_type === 'waiting') {
    payload.wait_days = d.wait_days
  } else if (d.response_type === 'similar') {
    payload.analogs = [{ name: d.analog_name, price: d.analog_price }]
  }
  const res = await fetch(`/api/v1/surveys/assignments/${assignmentId}/respond`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(payload)
  })
  if (res.ok) {
    await loadRequests()
  } else {
    const data = await res.json()
    error.value = data?.error?.message || 'Ошибка отправки ответа'
  }
}

onMounted(loadRequests)
</script>
