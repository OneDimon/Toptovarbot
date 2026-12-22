import { onMounted, ref } from 'vue'
import { normalizeApiError } from '../../shared/api/client'
import { fetchChats } from './api'

export function useChatsList() {
  const loading = ref(true)
  const error = ref('')
  const community = ref(null)
  const directRooms = ref([])

  async function loadChats() {
    loading.value = true
    error.value = ''
    try {
      const data = await fetchChats()
      community.value = data?.community || null
      directRooms.value = Array.isArray(data?.direct) ? data.direct : []
    } catch (err) {
      error.value = normalizeApiError(err).message
    } finally {
      loading.value = false
    }
  }

  function formatTime(value) {
    if (!value) return ''
    const parsed = new Date(value)
    if (Number.isNaN(parsed.getTime())) return ''
    return parsed.toLocaleString('ru-RU', {
      day: 'numeric',
      month: 'short',
      hour: '2-digit',
      minute: '2-digit'
    })
  }

  onMounted(loadChats)

  return {
    loading,
    error,
    community,
    directRooms,
    loadChats,
    formatTime
  }
}
