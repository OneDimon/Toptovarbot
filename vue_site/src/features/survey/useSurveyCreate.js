import { onBeforeUnmount, onMounted, ref } from 'vue'
import { apiClient, normalizeApiError } from '../../shared/api/client'
import { formatScheduledMsk } from './surveySchedule'

export function useSurveyCreate() {
  const category = ref(null)
  const productName = ref('')
  const photoFieldRef = ref(null)
  const historyRef = ref(null)
  const photo = ref(null)
  const preview = ref('')
  const submitting = ref(false)
  const error = ref('')
  const createdSurvey = ref(null)
  const surveyWindow = ref(null)
  const statusLabels = { draft: 'Черновик', active: 'Опрос отправлен', queued: 'Опрос в очереди', cancelled: 'Опрос отменён' }
  let uploadedPhotoUrl = ''

  function releasePreview() {
    if (preview.value) URL.revokeObjectURL(preview.value)
    preview.value = ''
  }

  function clearPhoto() {
    releasePreview()
    photo.value = null
    uploadedPhotoUrl = ''
    photoFieldRef.value?.reset()
    error.value = ''
  }

  function pickPhotoFile(file) {
    releasePreview()
    uploadedPhotoUrl = ''
    photo.value = file
    preview.value = URL.createObjectURL(file)
    error.value = ''
  }

  async function sendSurvey(status) {
    if (submitting.value) return
    if (!category.value?.id || !productName.value) {
      error.value = 'Выберите категорию из списка и введите название товара.'
      return
    }
    if (!photo.value && !uploadedPhotoUrl) {
      error.value = 'Прикрепите фото товара.'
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
      if (!uploadedPhotoUrl) {
        error.value = 'Прикрепите фото товара.'
        return
      }
      const selected = category.value
      const { data } = await apiClient.post('/api/v1/surveys', {
        category_id: selected.id,
        category_name: [selected.category_one, selected.category_two, selected.category_three].filter(Boolean).join(' → '),
        product_name: productName.value,
        photo_url: uploadedPhotoUrl,
        status
      })
      createdSurvey.value = data
      historyRef.value?.refresh?.()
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
      historyRef.value?.refresh?.()
    } catch (failure) {
      error.value = normalizeApiError(failure).message
    } finally {
      submitting.value = false
    }
  }

  async function loadSurveyWindow() {
    try {
      const { data } = await apiClient.get('/api/v1/surveys/window')
      surveyWindow.value = data
    } catch {
      surveyWindow.value = null
    }
  }

  onMounted(loadSurveyWindow)
  onBeforeUnmount(releasePreview)

  return {
    category,
    productName,
    photoFieldRef,
    historyRef,
    preview,
    submitting,
    error,
    createdSurvey,
    surveyWindow,
    statusLabels,
    formatScheduledMsk,
    clearPhoto,
    pickPhotoFile,
    sendSurvey,
    cancelDraft
  }
}
