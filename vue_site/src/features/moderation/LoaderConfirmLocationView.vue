<template>
  <section class="confirm-location">
    <h1>Подтвердить точку продавца</h1>

    <div class="seller-picker">
      <FormField
        label="Продавец (имя, организация или контакт)"
        required
        hint="Начните вводить от 2 символов и выберите продавца из списка"
      >
        <input
          v-model.trim="query"
          type="text"
          maxlength="100"
          autocomplete="off"
          placeholder="Например: Иван, Садовод или @username"
          @input="onQueryInput"
        >
      </FormField>

      <p v-if="searching" class="seller-picker__hint">Ищем продавцов…</p>
      <ul v-else-if="dropdownOpen && sellers.length" class="seller-picker__dropdown" role="listbox">
        <li v-for="s in sellers" :key="s.seller_id">
          <button type="button" @click="selectSeller(s)">
            <strong>{{ s.name || `Продавец #${s.seller_id}` }}</strong>
            <span v-if="s.organization"> · {{ s.organization }}</span>
            <small v-if="s.name_of_place || s.address">
              {{ [s.name_of_place, s.address].filter(Boolean).join(', ') }}
            </small>
          </button>
        </li>
      </ul>
      <p v-else-if="dropdownOpen && query.length >= 2 && !searching" class="seller-picker__hint">
        Продавцы не найдены
      </p>
    </div>

    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="success" class="ok" role="status">{{ success }}</p>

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
import { onBeforeUnmount, ref } from 'vue'
import { apiClient, generateUuid } from '../../shared/api/client'
import FormField from '../../shared/ui/FormField.vue'
import PhotoUploadField from '../../shared/ui/PhotoUploadField.vue'

const query = ref('')
const searching = ref(false)
const dropdownOpen = ref(false)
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
let debounceTimer = null

function onQueryInput() {
  selected.value = null
  error.value = ''
  success.value = ''
  if (debounceTimer) clearTimeout(debounceTimer)
  if (query.value.length < 2) {
    sellers.value = []
    dropdownOpen.value = false
    return
  }
  debounceTimer = setTimeout(searchSellers, 250)
}

async function searchSellers() {
  if (query.value.length < 2) return
  searching.value = true
  dropdownOpen.value = true
  try {
    const { data } = await apiClient.get('/api/v1/moderation/sellers/search', {
      params: { q: query.value }
    })
    sellers.value = data
  } catch (err) {
    error.value = err.normalized?.message || 'Не удалось выполнить поиск.'
    sellers.value = []
  } finally {
    searching.value = false
  }
}

function selectSeller(seller) {
  selected.value = seller
  query.value = seller.name || seller.organization || `Продавец #${seller.seller_id}`
  dropdownOpen.value = false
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

onBeforeUnmount(() => {
  if (debounceTimer) clearTimeout(debounceTimer)
  if (previewUrl.value) URL.revokeObjectURL(previewUrl.value)
})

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
    query.value = ''
    sellers.value = []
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
.seller-picker { position: relative; display: grid; gap: 6px; }
.seller-picker__hint { margin: 0; font-size: 13px; color: #475569; }
.seller-picker__dropdown {
  list-style: none;
  margin: 0;
  padding: 4px;
  border: 1px solid #cbd5e1;
  border-radius: 10px;
  background: #fff;
  box-shadow: 0 8px 20px rgba(15, 23, 42, 0.08);
  display: grid;
  gap: 2px;
  max-height: 260px;
  overflow-y: auto;
}
.seller-picker__dropdown button {
  width: 100%;
  text-align: left;
  padding: 8px 10px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  cursor: pointer;
  display: grid;
  gap: 2px;
}
.seller-picker__dropdown button:hover { background: #eff6ff; }
.seller-picker__dropdown small { color: #64748b; font-size: 12px; }
.confirm-location__form { display: grid; gap: 10px; }
.error { color: #b91c1c; }
.ok { color: #065f46; }
</style>
