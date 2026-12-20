import { onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { apiClient, normalizeApiError } from '../../shared/api/client'

export function useSurveyResults() {
  const route = useRoute()
  const results = ref(null)
  const loading = ref(false)
  const error = ref('')

  async function loadResults() {
    const hash = route.query.hash
    const id = route.params.id
    if (!hash && !id) {
      error.value = 'Не указан идентификатор опроса'
      results.value = null
      return
    }
    loading.value = true
    error.value = ''
    try {
      const url = hash
        ? `/api/v1/surveys/by-hash/${encodeURIComponent(hash)}`
        : `/api/v1/surveys/${encodeURIComponent(id)}/results`
      const { data } = await apiClient.get(url)
      results.value = data
    } catch (e) {
      error.value = normalizeApiError(e).message || 'Ошибка загрузки результатов'
    } finally {
      loading.value = false
    }
  }

  onMounted(loadResults)
  watch(() => [route.query.hash, route.params.id], loadResults)

  return {
    results,
    loading,
    error
  }
}
