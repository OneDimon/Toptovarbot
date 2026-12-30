import { onMounted, ref } from 'vue'
import { apiClient } from '../../shared/api/client'

export function useAdminVectorSearchSettings() {
  const similarityThreshold = ref(0.6)
  const matchLimit = ref(50)
  const loading = ref(true)
  const loadError = ref('')
  const saving = ref(false)
  const saveError = ref('')
  const saveSuccess = ref(false)

  function applySettings(data) {
    similarityThreshold.value = data.similarity_threshold
    matchLimit.value = data.match_limit
  }

  async function loadSettings() {
    loading.value = true
    loadError.value = ''
    try {
      const { data } = await apiClient.get('/api/v1/admin/vector-search-settings')
      applySettings(data)
    } catch (err) {
      loadError.value = err.normalized?.message || 'Не удалось загрузить настройки поиска.'
    } finally {
      loading.value = false
    }
  }

  async function saveSettings() {
    if (saving.value) return
    saveError.value = ''
    saveSuccess.value = false
    saving.value = true
    try {
      const { data } = await apiClient.put('/api/v1/admin/vector-search-settings', {
        similarity_threshold: Number(similarityThreshold.value),
        match_limit: Number(matchLimit.value)
      })
      applySettings(data)
      saveSuccess.value = true
    } catch (err) {
      saveError.value = err.normalized?.message || 'Не удалось сохранить настройки поиска.'
    } finally {
      saving.value = false
    }
  }

  onMounted(loadSettings)

  return {
    similarityThreshold,
    matchLimit,
    loading,
    loadError,
    saving,
    saveError,
    saveSuccess,
    loadSettings,
    saveSettings
  }
}
