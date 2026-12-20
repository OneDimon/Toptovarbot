import { computed, onMounted, ref } from 'vue'
import { apiClient } from '../../shared/api/client'

export function useSellerVerification() {
  const task = ref(null)
  const loading = ref(true)
  const requesting = ref(false)
  const error = ref('')

  const fullLink = computed(() => (task.value?.qr_link ? `${window.location.origin}${task.value.qr_link}` : ''))

  async function loadMy() {
    loading.value = true
    try {
      const { data } = await apiClient.get('/api/v1/verification/my')
      task.value = data
    } catch {
      task.value = null
    } finally {
      loading.value = false
    }
  }

  async function requestQr() {
    requesting.value = true
    error.value = ''
    try {
      const { data } = await apiClient.post('/api/v1/verification/request')
      task.value = data
    } catch (err) {
      error.value = err.normalized?.message || 'Не удалось запросить QR-верификацию.'
    } finally {
      requesting.value = false
    }
  }

  onMounted(loadMy)

  return {
    task,
    loading,
    requesting,
    error,
    fullLink,
    requestQr
  }
}
