<template>
  <section class="confirm-location">
    <h1>Подтвердить точку продавца</h1>

    <form class="confirm-location__search" @submit.prevent="searchSellers">
      <FormField label="Имя, организация или контакт продавца" required>
        <input v-model.trim="query" type="text" required maxlength="100" :disabled="searching">
      </FormField>
      <button type="submit" :disabled="searching">
        {{ searching ? 'Ищем…' : 'Найти' }}
      </button>
    </form>

    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="success" class="ok" role="status">{{ success }}</p>

    <ul v-if="sellers.length" class="confirm-location__list">
      <li v-for="s in sellers" :key="s.seller_id">
        <button type="button" :class="{ active: selected?.seller_id === s.seller_id }" @click="selectSeller(s)">
          {{ s.name || `Продавец #${s.seller_id}` }}
          <span v-if="s.organization"> · {{ s.organization }}</span>
        </button>
      </li>
    </ul>

    <form v-if="selected" class="confirm-location__form" @submit.prevent="submitCheck">
      <h2>Проверка: {{ selected.name || `Продавец #${selected.seller_id}` }}</h2>
      <FormField label="Фактический адрес" required>
        <input v-model.trim="textAddress" type="text" required maxlength="2000" :disabled="saving">
      </FormField>
      <PhotoUploadField
        ref="photoRef"
        label="Фото проверки"
        required
        :disabled="saving"
        :preview-url="previewUrl"
        :error="photoError"
        @select="pickPhoto"
        @clear="clearPhoto"
        @error="photoError = $event"
      />
      <FormField label="Комментарий" optional-hint="необязательно">
        <textarea v-model.trim="commentLoader" maxlength="2000" :disabled="saving" />
      </FormField>
      <button type="submit" :disabled="saving">
        {{ saving ? 'Отправляем…' : 'Отправить на модерацию' }}
      </button>
    </form>
  </section>
</template>

<script setup>
import { ref } from 'vue'
import { apiClient, generateUuid } from '../../shared/api/client'
import FormField from '../../shared/ui/FormField.vue'
import PhotoUploadField from '../../shared/ui/PhotoUploadField.vue'

const query = ref('')
const searching = ref(false)
const sellers = ref([])
const selected = ref(null)

const textAddress = ref('')
const commentLoader = ref('')
const photoFile = ref(null)
const previewUrl = ref('')
const photoError = ref('')
const photoRef = ref(null)

const saving = ref(false)
const error = ref('')
const success = ref('')

async function searchSellers() {
  if (!query.value || searching.value) return
  searching.value = true
  error.value = ''
  success.value = ''
  try {
    const { data } = await apiClient.get('/api/v1/moderation/sellers/search', {
      params: { q: query.value }
    })
    sellers.value = data
    if (!data.length) error.value = 'Продавцы не найдены.'
  } catch (err) {
    error.value = err.normalized?.message || 'Не удалось выполнить поиск.'
  } finally {
    searching.value = false
  }
}

function selectSeller(seller) {
  selected.value = seller
  textAddress.value = seller.address || ''
  error.value = ''
  success.value = ''
}

function pickPhoto(file) {
  if (previewUrl.value) URL.revokeObjectURL(previewUrl.value)
  photoFile.value = file
  previewUrl.value = URL.createObjectURL(file)
  photoError.value = ''
}

function clearPhoto() {
  if (previewUrl.value) URL.revokeObjectURL(previewUrl.value)
  photoFile.value = null
  previewUrl.value = ''
  photoError.value = ''
}

async function submitCheck() {
  if (!selected.value || saving.value) return
  if (!photoFile.value) {
    photoError.value = 'Прикрепите фото проверки.'
    return
  }
  saving.value = true
  error.value = ''
  success.value = ''
  try {
    const fd = new FormData()
    fd.append('file', photoFile.value)
    const { data: uploaded } = await apiClient.post('/api/v1/moderation/photos', fd, {
      headers: { 'Content-Type': 'multipart/form-data' }
    })
    await apiClient.post(
      '/api/v1/moderation/location-checks',
      {
        seller_id: selected.value.seller_id,
        text_address: textAddress.value,
        photo: uploaded.photo_url,
        comment_loader: commentLoader.value || null
      },
      { headers: { 'Idempotency-Key': generateUuid() } }
    )
    success.value = 'Проверка отправлена администратору.'
    selected.value = null
    clearPhoto()
    photoRef.value?.reset()
    commentLoader.value = ''
  } catch (err) {
    error.value = err.normalized?.message || 'Не удалось отправить проверку.'
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.confirm-location { max-width: 720px; margin: 0 auto; padding: 16px; display: grid; gap: 14px; }
.confirm-location__search, .confirm-location__form { display: grid; gap: 10px; }
.confirm-location__list { list-style: none; padding: 0; display: grid; gap: 8px; }
.confirm-location__list button.active { background: #2563eb; color: #fff; }
.error { color: #b91c1c; }
.ok { color: #065f46; }
</style>
