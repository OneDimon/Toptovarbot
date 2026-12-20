import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { apiClient, generateUuid } from '../../shared/api/client'

export function useVerifierTasks() {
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

  return {
    tokenInput,
    tasks,
    activeTask,
    loading,
    busy,
    error,
    resultMsg,
    contact1,
    contact2,
    previewUrl,
    photoError,
    photoRef,
    lookupToken,
    takeTask,
    pickPhoto,
    clearPhoto,
    submitTask
  }
}
