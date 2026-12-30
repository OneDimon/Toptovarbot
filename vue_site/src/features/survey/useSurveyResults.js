import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { apiClient, normalizeApiError } from '../../shared/api/client'
import { lastSyncTick } from '../notifications/notificationsStore'
import { formatScheduledMsk } from './surveySchedule'

const SURVEY_STATUS_LABELS = {
  active: 'Активен',
  queued: 'В очереди',
  closed: 'Завершён',
  cancelled: 'Отменён',
  draft: 'Черновик'
}

export function surveyStatusLabel(status) {
  return SURVEY_STATUS_LABELS[status] || status || ''
}

export function responseTypeLabel(item) {
  const type = typeof item === 'string' ? item : item?.response_type
  if (type === 'in_stock') return 'В наличии'
  if (type === 'similar') return 'Похожий товар'
  if (type === 'waiting') {
    const days = typeof item === 'object' ? item?.wait_days : null
    return days != null ? `Ожидается (${days} дн.)` : 'Ожидается'
  }
  if (type === 'out_of_stock') return 'Нет в наличии'
  return type || ''
}

export function formatPrice(value) {
  if (value === null || value === undefined || value === '') return ''
  const numeric = Number(value)
  if (Number.isFinite(numeric)) {
    return `${numeric.toLocaleString('ru-RU')} ₽`
  }
  return `${value} ₽`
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

export function formatExpectedOn(value) {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return ''
  const date = new Date(`${value}T00:00:00Z`)
  if (Number.isNaN(date.getTime()) || date.toISOString().slice(0, 10) !== value) return ''
  const [year, month, day] = value.split('-')
  return `${day}.${month}.${year}`
}

export function sellerTitle(item) {
  return item?.seller_organization || item?.seller_name || `Продавец #${item?.seller_id ?? ''}`
}

export function sellerLocation(item) {
  return [item?.seller_market, item?.seller_address].filter(Boolean).join(', ')
}

export function cardPrice(item) {
  if (!item) return null
  if (item.response_type === 'in_stock') {
    return item.price ?? null
  }
  if (item.response_type === 'similar') {
    const firstAnalog = Array.isArray(item.analogs) ? item.analogs[0] : null
    return firstAnalog?.price ?? item.price ?? null
  }
  return item.price ?? null
}

export function isPhotoUrl(url) {
  return typeof url === 'string' && (url.startsWith('/api/v1/surveys/photos/') || url.startsWith('http'))
}

export function useSurveyResults() {
  const route = useRoute()
  const results = ref(null)
  const loading = ref(false)
  const error = ref('')

  let inFlightLoad = null
  let requestSeq = 0

  async function loadResults({ silent = false } = {}) {
    if (silent && inFlightLoad) return inFlightLoad
    const hash = route.query.hash
    const id = route.params.id
    if (!hash && !id) {
      if (!silent) {
        error.value = 'Не указан идентификатор опроса'
        results.value = null
      }
      return
    }
    const seq = ++requestSeq
    if (!silent) {
      loading.value = true
      error.value = ''
    }
    const req = (async () => {
      try {
        const url = hash
          ? `/api/v1/surveys/by-hash/${encodeURIComponent(hash)}`
          : `/api/v1/surveys/${encodeURIComponent(id)}/results`
        const { data } = await apiClient.get(url)
        if (seq !== requestSeq) return
        results.value = data
      } catch (e) {
        if (!silent && seq === requestSeq) {
          error.value = normalizeApiError(e).message || 'Ошибка загрузки результатов'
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

  function onFocusOrVisible() {
    if (typeof document !== 'undefined' && document.visibilityState === 'hidden') return
    loadResults({ silent: true })
  }

  watch(() => [route.query.hash, route.params.id], () => {
    loadResults()
  })

  watch(lastSyncTick, () => {
    loadResults({ silent: true })
  })

  onMounted(() => {
    loadResults()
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
    results,
    loading,
    error,
    loadResults,
    surveyStatusLabel,
    responseTypeLabel,
    formatPrice,
    formatDate,
    formatExpectedOn,
    formatScheduledMsk,
    sellerTitle,
    sellerLocation,
    cardPrice,
    isPhotoUrl
  }
}
