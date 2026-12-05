<template>
  <div class="survey-create">
    <h1>Создать опрос</h1>
    <form @submit.prevent="submitSurvey">
      <label>
        Категория (ID)
        <input v-model.number="form.category_id" type="number" placeholder="ID категории" />
      </label>
      <label>
        Название товара
        <input v-model="form.product_name" type="text" required placeholder="Например, iPhone 15" />
      </label>
      <label>
        Фото (URL, опционально)
        <input v-model="form.photo_url" type="url" placeholder="https://..." />
      </label>
      <div class="actions">
        <button type="submit" :disabled="submitting">Отправить опрос</button>
        <button type="button" @click="saveDraft" :disabled="submitting">Сохранить черновик</button>
        <button v-if="createdSurvey" type="button" @click="cancelDraft" :disabled="submitting">Отменить</button>
      </div>
    </form>
    <p v-if="error" class="error">{{ error }}</p>
    <p v-if="createdSurvey" class="success">
      Опрос #{{ createdSurvey.id }} ({{ createdSurvey.status }}).
      <a :href="`/catalog/?hash=${createdSurvey.result_hash}`">Результаты</a>
    </p>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { apiClient, normalizeApiError } from '../../shared/api/client'

const form = reactive({
  category_id: null,
  product_name: '',
  photo_url: ''
})
const submitting = ref(false)
const error = ref('')
const createdSurvey = ref(null)

async function sendSurvey(status) {
  submitting.value = true
  error.value = ''
  try {
    const { data } = await apiClient.post('/api/v1/surveys', {
      category_id: form.category_id || null,
      product_name: form.product_name,
      photo_url: form.photo_url || null,
      status
    })
    createdSurvey.value = data
  } catch (e) {
    error.value = normalizeApiError(e).message
  } finally {
    submitting.value = false
  }
}

const submitSurvey = () => sendSurvey('active')
const saveDraft = () => sendSurvey('draft')

async function cancelDraft() {
  if (!createdSurvey.value) return
  submitting.value = true
  error.value = ''
  try {
    const { data } = await apiClient.post(`/api/v1/surveys/${createdSurvey.value.id}/cancel`)
    createdSurvey.value = data
  } catch (e) {
    error.value = normalizeApiError(e).message
  } finally {
    submitting.value = false
  }
}
</script>
