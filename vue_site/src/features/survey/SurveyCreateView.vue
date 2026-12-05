<template>
  <section class="survey-create">
    <h1>Создать опрос</h1>
    <form class="survey-create__form" @submit.prevent="sendSurvey('active')">
      <CategoryPicker id="survey-category" :disabled="submitting" @select="category = $event" />
      <label class="survey-create__field">
        <span>Название товара</span>
        <input v-model.trim="productName" type="text" required maxlength="500" :disabled="submitting"
          placeholder="Например, iPhone 15">
      </label>
      <label class="survey-create__field">
        <span>Фото товара <small>необязательно</small></span>
        <input ref="fileInput" type="file" accept="image/jpeg,image/png,image/webp"
          :disabled="submitting" aria-describedby="survey-photo-hint" @change="pickPhoto">
        <small id="survey-photo-hint">JPEG, PNG или WebP, до 10 МБ</small>
      </label>
      <div v-if="preview" class="survey-create__preview">
        <img :src="preview" alt="Предпросмотр фото товара">
        <button type="button" :disabled="submitting" @click="clearPhoto">Убрать фото</button>
      </div>
      <p v-if="error" class="survey-create__error" role="alert">{{ error }}</p>
      <div class="survey-create__actions">
        <button type="submit" :disabled="submitting">{{ submitting ? 'Подождите…' : 'Отправить опрос' }}</button>
        <button type="button" :disabled="submitting" @click="sendSurvey('draft')">Сохранить черновик</button>
        <button v-if="createdSurvey && ['draft', 'active'].includes(createdSurvey.status)" type="button"
          :disabled="submitting" @click="cancelDraft">Отменить опрос</button>
      </div>
      <p v-if="createdSurvey" role="status">
        {{ statusLabels[createdSurvey.status] || createdSurvey.status }} №{{ createdSurvey.id }}.
        <a :href="`/catalog/?hash=${createdSurvey.result_hash}`">Результаты</a>
      </p>
    </form>
  </section>
</template>

<script setup>
import { onBeforeUnmount, ref } from 'vue'
import CategoryPicker from '../catalog/CategoryPicker.vue'
import { apiClient, normalizeApiError } from '../../shared/api/client'

const category = ref(null)
const productName = ref('')
const fileInput = ref(null)
const photo = ref(null)
const preview = ref('')
const submitting = ref(false)
const error = ref('')
const createdSurvey = ref(null)
const statusLabels = { draft: 'Черновик', active: 'Опрос отправлен', cancelled: 'Опрос отменён' }
let uploadedPhotoUrl = ''

function releasePreview() {
  if (preview.value) URL.revokeObjectURL(preview.value)
  preview.value = ''
}

function clearPhoto() {
  releasePreview()
  photo.value = null
  uploadedPhotoUrl = ''
  if (fileInput.value) fileInput.value.value = ''
  error.value = ''
}

function pickPhoto(event) {
  const file = event.target.files[0]
  releasePreview()
  uploadedPhotoUrl = ''
  photo.value = null
  error.value = ''
  if (!file) return
  if (file.size > 10 * 1024 * 1024 || !['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
    event.target.value = ''
    error.value = 'Выберите фото JPEG, PNG или WebP размером до 10 МБ.'
    return
  }
  photo.value = file
  preview.value = URL.createObjectURL(file)
}

async function sendSurvey(status) {
  if (submitting.value) return
  if (!category.value?.id || !productName.value) {
    error.value = 'Выберите категорию из списка и введите название товара.'
    return
  }

  submitting.value = true
  error.value = ''
  try {
    if (photo.value && !uploadedPhotoUrl) {
      const file = new FormData()
      file.append('file', photo.value)
      const { data } = await apiClient.post('/api/v1/surveys/photos', file, {
        headers: { 'Content-Type': 'multipart/form-data' }
      })
      uploadedPhotoUrl = data.photo_url
    }
    const selected = category.value
    const { data } = await apiClient.post('/api/v1/surveys', {
      category_id: selected.id,
      category_name: [selected.category_one, selected.category_two, selected.category_three].filter(Boolean).join(' → '),
      product_name: productName.value,
      photo_url: uploadedPhotoUrl || null,
      status
    })
    createdSurvey.value = data
  } catch (failure) {
    const { status, message } = normalizeApiError(failure)
    error.value = status === 413 ? 'Файл превышает допустимый размер.' : message
  } finally {
    submitting.value = false
  }
}

async function cancelDraft() {
  submitting.value = true
  error.value = ''
  try {
    const { data } = await apiClient.post(`/api/v1/surveys/${createdSurvey.value.id}/cancel`)
    createdSurvey.value = data
  } catch (failure) {
    error.value = normalizeApiError(failure).message
  } finally {
    submitting.value = false
  }
}

onBeforeUnmount(releasePreview)
</script>

<style scoped>
.survey-create { max-width: 680px; padding-top: clamp(.5rem, 3vw, 2rem); }
.survey-create h1 { margin: 0 0 1.25rem; font-size: clamp(1.7rem, 4vw, 2.45rem); letter-spacing: -.035em; }
.survey-create__form { display: grid; gap: 1.25rem; padding: clamp(1rem, 3vw, 1.5rem); background: #fff; border: 1px solid #dfe7f1; border-radius: 16px; }
.survey-create__field { display: grid; gap: .45rem; min-width: 0; color: #334155; font-weight: 650; }
.survey-create__field small { color: #64748b; font-weight: 400; }
.survey-create__field input[type="file"] { width: 100%; padding: .5rem; border: 1px dashed #94a3b8; border-radius: 10px; font: inherit; }
.survey-create__field input::file-selector-button { padding: .45rem .7rem; margin-right: .5rem; border: 0; border-radius: 7px; color: #1e3a8a; background: #eff6ff; cursor: pointer; }
.survey-create__preview, .survey-create__actions { display: flex; flex-wrap: wrap; align-items: center; gap: .6rem; }
.survey-create__preview img { width: 96px; height: 96px; object-fit: cover; border-radius: 10px; }
.survey-create__error { color: #b91c1c; }
.survey-create__form p { margin: 0; }
@media (max-width: 480px) { .survey-create__actions button { width: 100%; } }
</style>
