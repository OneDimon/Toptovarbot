<template>
  <section class="verifier-tasks">
    <h1>QR-верификация точек</h1>

    <form class="verifier-tasks__token" @submit.prevent="lookupToken">
      <FormField label="Токен из QR или ссылки" optional-hint="ручной ввод">
        <input v-model.trim="tokenInput" type="text" maxlength="128" placeholder="Вставьте токен">
      </FormField>
      <button type="submit" :disabled="busy || !tokenInput">Открыть по токену</button>
    </form>

    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="resultMsg" class="ok" role="status">{{ resultMsg }}</p>

    <div v-if="activeTask" class="verifier-tasks__active">
      <h2>Задание #{{ activeTask.id }} · {{ activeTask.seller_name || `Продавец #${activeTask.seller_id}` }}</h2>
      <p v-if="activeTask.organization">Организация: {{ activeTask.organization }}</p>
      <p v-if="activeTask.name_of_place || activeTask.address">
        Точка: {{ [activeTask.name_of_place, activeTask.address].filter(Boolean).join(', ') }}
      </p>

      <button v-if="activeTask.status === 'pending'" type="button" :disabled="busy" @click="takeTask(activeTask.id)">
        Взять задание
      </button>

      <form v-else-if="activeTask.status === 'taken'" class="verifier-tasks__submit" @submit.prevent="submitTask">
        <FormField label="Контакт 1 (у продавца)" required>
          <input v-model.trim="contact1" type="text" required maxlength="200" :disabled="busy">
        </FormField>
        <FormField label="Контакт 2 (у продавца)" required>
          <input v-model.trim="contact2" type="text" required maxlength="200" :disabled="busy">
        </FormField>
        <PhotoUploadField
          ref="photoRef"
          label="Фото точки"
          required
          :disabled="busy"
          :preview-url="previewUrl"
          :error="photoError"
          @select="pickPhoto"
          @clear="clearPhoto"
          @error="photoError = $event"
        />
        <button type="submit" :disabled="busy">
          {{ busy ? 'Проверяем…' : 'Отправить результат' }}
        </button>
      </form>
    </div>

    <h2>Очередь заданий</h2>
    <LoadingState v-if="loading" message="Загружаем очередь…" />
    <EmptyState v-else-if="!tasks.length" message="Открытых заданий пока нет." />
    <ul v-else class="verifier-tasks__list">
      <li v-for="t in tasks" :key="t.id">
        <strong>#{{ t.id }}</strong> · {{ t.seller_name || `Продавец #${t.seller_id}` }}
        <p v-if="t.name_of_place || t.address">{{ [t.name_of_place, t.address].filter(Boolean).join(', ') }}</p>
        <button type="button" :disabled="busy" @click="takeTask(t.id)">Взять задание</button>
      </li>
    </ul>
  </section>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { apiClient, generateUuid } from '../../shared/api/client'
import EmptyState from '../../shared/ui/EmptyState.vue'
import FormField from '../../shared/ui/FormField.vue'
import LoadingState from '../../shared/ui/LoadingState.vue'
import PhotoUploadField from '../../shared/ui/PhotoUploadField.vue'

const route = useRoute()
const tokenInput = ref(String(route.query.token || ''))
const tasks = ref([])
const activeTask = ref(null)
const loading = ref(true)
const busy = ref(false)
const error = ref('')
const resultMsg = ref('')

const contact1 = ref('')
const contact2 = ref('')
const photoFile = ref(null)
const previewUrl = ref('')
const photoError = ref('')
const photoRef = ref(null)

async function loadTasks() {
  loading.value = true
  try {
    const { data } = await apiClient.get('/api/v1/verification/tasks')
    tasks.value = data
  } catch (err) {
    error.value = err.normalized?.message || 'Не удалось загрузить очередь.'
  } finally {
    loading.value = false
  }
}

async function lookupToken() {
  if (!tokenInput.value) return
  busy.value = true
  error.value = ''
  try {
    const { data } = await apiClient.get('/api/v1/verification/by-token', { params: { token: tokenInput.value } })
    activeTask.value = data
  } catch (err) {
    error.value = err.normalized?.message || 'QR-код не найден.'
  } finally {
    busy.value = false
  }
}

async function takeTask(taskId) {
  busy.value = true
  error.value = ''
  resultMsg.value = ''
  try {
    const { data } = await apiClient.post(
      `/api/v1/verification/tasks/${taskId}/take`,
      {},
      { headers: { 'Idempotency-Key': generateUuid() } }
    )
    activeTask.value = data.task
    await loadTasks()
  } catch (err) {
    error.value = err.normalized?.message || 'Не удалось взять задание.'
  } finally {
    busy.value = false
  }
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

async function submitTask() {
  if (!activeTask.value || busy.value) return
  if (!photoFile.value) {
    photoError.value = 'Прикрепите фото точки.'
    return
  }
  busy.value = true
  error.value = ''
  resultMsg.value = ''
  try {
    const fd = new FormData()
    fd.append('file', photoFile.value)
    const { data: uploaded } = await apiClient.post('/api/v1/verification/photos', fd, {
      headers: { 'Content-Type': 'multipart/form-data' }
    })
    const { data } = await apiClient.post(
      `/api/v1/verification/tasks/${activeTask.value.id}/submit`,
      {
        submitted_contacts: [contact1.value, contact2.value],
        location_photo: uploaded.photo_url
      },
      { headers: { 'Idempotency-Key': generateUuid() } }
    )
    activeTask.value = null
    contact1.value = ''
    contact2.value = ''
    clearPhoto()
    photoRef.value?.reset()
    resultMsg.value = data.task.status === 'confirmed'
      ? `Верификация подтверждена! Начислено +${data.bonus_awarded} коинов.`
      : 'Контакты не совпали (менее 2 совпадений). Бонус: 0.'
    await loadTasks()
  } catch (err) {
    error.value = err.normalized?.message || 'Не удалось отправить результат.'
  } finally {
    busy.value = false
  }
}

onMounted(async () => {
  await loadTasks()
  if (tokenInput.value) await lookupToken()
})
</script>

<style scoped>
.verifier-tasks { max-width: 720px; margin: 0 auto; padding: 16px; display: grid; gap: 14px; }
.verifier-tasks__token, .verifier-tasks__submit { display: grid; gap: 10px; }
.verifier-tasks__active { padding: 12px; border: 1px solid #cbd5e1; border-radius: 10px; display: grid; gap: 10px; }
.verifier-tasks__list { list-style: none; padding: 0; display: grid; gap: 10px; }
.verifier-tasks__list li { padding: 10px; border: 1px solid #e2e8f0; border-radius: 10px; display: grid; gap: 6px; }
.error { color: #b91c1c; }
.ok { color: #065f46; }
</style>
