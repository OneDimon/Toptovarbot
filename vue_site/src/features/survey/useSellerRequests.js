import { onMounted, reactive, ref } from 'vue'
import { apiClient, normalizeApiError } from '../../shared/api/client'

export function useSellerRequests() {
  const requests = ref([])
  const drafts = reactive({})
  const loading = ref(false)
  const error = ref('')

  async function loadRequests() {
    loading.value = true
    error.value = ''
    try {
      const { data } = await apiClient.get('/api/v1/surveys/seller/requests')
      requests.value = data
      for (const item of data) {
        if (!drafts[item.assignment_id]) {
          drafts[item.assignment_id] = {
            response_type: 'in_stock',
            price: null,
            quantity: 1,
            photo_url: '',
            wait_days: 1,
            analog_name: '',
            analog_price: null
          }
        }
      }
    } catch (e) {
      error.value = normalizeApiError(e).message
    } finally {
      loading.value = false
    }
  }

  async function submitResponse(assignmentId) {
    const d = drafts[assignmentId]
    const payload = { response_type: d.response_type }
    if (d.response_type === 'in_stock') {
      payload.price = d.price
      payload.quantity = d.quantity
      payload.photo_url = d.photo_url || null
    } else if (d.response_type === 'waiting') {
      payload.wait_days = d.wait_days
    } else if (d.response_type === 'similar') {
      payload.analogs = [{ name: d.analog_name, price: d.analog_price }]
    }
    error.value = ''
    try {
      await apiClient.post(`/api/v1/surveys/assignments/${assignmentId}/respond`, payload)
      await loadRequests()
    } catch (e) {
      error.value = normalizeApiError(e).message
    }
  }

  onMounted(loadRequests)

  return {
    requests,
    drafts,
    loading,
    error,
    submitResponse
  }
}
