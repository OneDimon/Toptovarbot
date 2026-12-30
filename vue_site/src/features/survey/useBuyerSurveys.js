import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { apiClient, normalizeApiError } from '../../shared/api/client'
import { lastSyncTick } from '../notifications/notificationsStore'
import { formatScheduledMsk } from './surveySchedule'

const STATUS_LABELS = {
  active: 'Активен',
  queued: 'В очереди',
  draft: 'Черновик',
  cancelled: 'Отменён',
  closed: 'Завершён'
}

export function statusLabel(status) {
  return STATUS_LABELS[status] || status || ''
}

export function formatDate(iso) {
  if (!iso) return ''
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleString('ru-RU', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit'
  })
}

export function useBuyerSurveys() {
  const items = ref([])
  const total = ref(0)
  const loading = ref(true)
  const error = ref('')
  const statusFilter = ref('all')
  const busyId = ref(null)

  let inFlightLoad = null
  let requestSeq = 0

  async function loadSurveys({ silent = false } = {}) {
    if (silent && inFlightLoad) return inFlightLoad
    const seq = ++requestSeq
    if (!silent) {
      loading.value = true
      error.value = ''
    }

    const req = (async () => {
      try {
        const params = statusFilter.value !== 'all' ? { status: statusFilter.value } : {}
        const { data } = await apiClient.get('/api/v1/surveys/my', { params })
        if (seq !== requestSeq) return
        const list = Array.isArray(data?.items) ? data.items : []
        items.value = list
        total.value = Number(data?.total ?? list.length)
      } catch (failure) {
        if (!silent && seq === requestSeq) {
          error.value = normalizeApiError(failure).message || 'Не удалось загрузить историю опросов.'
        }
      } finally {
        if (seq === requestSeq) {
          if (!silent) {
            loading.value = false
          }
          inFlightLoad = null
        }
      }
    })()

    inFlightLoad = req
    return req
  }

  async function cancelSurvey(surveyId) {
    if (busyId.value !== null) return
    busyId.value = surveyId
    error.value = ''
    try {
      await apiClient.post(`/api/v1/surveys/${surveyId}/cancel`)
      await loadSurveys({ silent: true })
    } catch (failure) {
      error.value = normalizeApiError(failure).message || 'Не удалось отменить опрос.'
    } finally {
      busyId.value = null
    }
  }

  function onFocusOrVisible() {
    if (typeof document !== 'undefined' && document.visibilityState === 'hidden') return
    loadSurveys({ silent: true })
  }

  watch(statusFilter, () => {
    loadSurveys()
  })

  watch(lastSyncTick, () => {
    loadSurveys({ silent: true })
  })

  onMounted(() => {
    loadSurveys()
    if (typeof window !== 'undefined') {
      window.addEventListener('focus', onFocusOrVisible)
      document.addEventListener('visibilitychange', onFocusOrVisible)
    }
  })

  onBeforeUnmount(() => {
    if (typeof window !== 'undefined') {
      window.removeEventListener('focus', onFocusOrVisible)
      document.removeEventListener('visibilitychange', onFocusOrVisible)
    }
  })

  return {
    items,
    total,
    loading,
    error,
    statusFilter,
    busyId,
    loadSurveys,
    cancelSurvey,
    statusLabel,
    formatDate,
    formatScheduledMsk
  }
}
