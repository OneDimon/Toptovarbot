import { onMounted, ref } from 'vue'
import { apiClient } from '../../shared/api/client'

export function useAdminSurveySettings() {
  const startTime = ref('06:00')
  const endTime = ref('18:00')
  const cacheTtlHours = ref(72)
  const batchSize = ref(50)
  const loading = ref(true)
  const loadError = ref('')
  const saving = ref(false)
  const saveError = ref('')
  const saveSuccess = ref(false)

  function applySettings(data) {
    startTime.value = data.start_time
    endTime.value = data.end_time
    cacheTtlHours.value = data.cache_ttl_hours
    batchSize.value = data.batch_size
  }

  async function loadSettings() {
    loading.value = true
    loadError.value = ''
    try {
      const { data } = await apiClient.get('/api/v1/admin/survey-settings')
      applySettings(data)
    } catch (err) {
      loadError.value = err.normalized?.message || 'Не удалось загрузить настройки.'
    } finally {
      loading.value = false
    }
  }

  async function saveSettings() {
    if (saving.value) return
    saveError.value = ''
    saveSuccess.value = false
    if (startTime.value >= endTime.value) {
      saveError.value = 'Начало окна должно быть раньше конца.'
      return
    }
    saving.value = true
    try {
      const { data } = await apiClient.put('/api/v1/admin/survey-settings', {
        start_time: startTime.value,
        end_time: endTime.value,
        cache_ttl_hours: Number(cacheTtlHours.value),
        batch_size: Number(batchSize.value)
      })
      applySettings(data)
      saveSuccess.value = true
    } catch (err) {
      saveError.value = err.normalized?.message || 'Не удалось сохранить настройки.'
    } finally {
      saving.value = false
    }
  }

  onMounted(loadSettings)

  return { startTime, endTime, cacheTtlHours, batchSize, loading, loadError, saving, saveError, saveSuccess, loadSettings, saveSettings }
}
