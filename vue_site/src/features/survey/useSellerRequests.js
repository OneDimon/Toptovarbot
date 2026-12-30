import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { apiClient, normalizeApiError } from '../../shared/api/client'
import { lastSyncTick } from '../notifications/notificationsStore'

function getPollIntervalMs() {
  if (typeof window === 'undefined') return 10000
  const custom = Number(window.__TT_LIVE_POLL_MS)
  return Number.isFinite(custom) && custom > 0 ? custom : 10000
}

export function todayMsk() {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Europe/Moscow', year: 'numeric', month: '2-digit', day: '2-digit'
  }).formatToParts(new Date())
  const value = Object.fromEntries(parts.map(({ type, value }) => [type, value]))
  return `${value.year}-${value.month}-${value.day}`
}

export function validExpectedOn(value, today = todayMsk()) {
  if (!value) return true
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false
  const date = new Date(`${value}T00:00:00Z`)
  return !Number.isNaN(date.getTime()) && date.toISOString().slice(0, 10) === value && value >= today
}

export function useSellerRequests() {
  const requests = ref([])
  const drafts = reactive({})
  const currentIndex = ref(0)
  const loading = ref(false)
  const submitting = ref(false)
  const error = ref('')
  const successMessage = ref('')
  const nowMs = ref(Date.now())
  const minExpectedOn = ref(todayMsk())

  const photoFieldRef = ref(null)
  const photoFile = ref(null)
  const photoPreviewUrl = ref('')
  const photoError = ref('')
  let uploadedPhotoUrl = ''
  let timerId = null
  let pollTimerId = null
  let syncing = false

  const currentRequest = computed(() => requests.value[currentIndex.value] || null)
  const currentDraft = computed(() => (
    currentRequest.value ? drafts[currentRequest.value.assignment_id] : null
  ))

  const remainingSeconds = computed(() => {
    const item = currentRequest.value
    if (!item) return 0
    if (item.expires_at) {
      const expiresMs = new Date(item.expires_at).getTime()
      if (Number.isFinite(expiresMs)) {
        return Math.max(0, Math.floor((expiresMs - nowMs.value) / 1000))
      }
    }
    return Math.max(0, Number(item.remaining_seconds ?? 0))
  })

  const formattedTimer = computed(() => {
    const total = remainingSeconds.value
    const mins = String(Math.floor(total / 60)).padStart(2, '0')
    const secs = String(total % 60).padStart(2, '0')
    return `${mins}:${secs}`
  })

  const isCurrentExpired = computed(() => (
    currentRequest.value?.is_expired === true || remainingSeconds.value <= 0
  ))
  const isTimerUrgent = computed(() => remainingSeconds.value < 300)

  function releasePreview() {
    if (photoPreviewUrl.value) URL.revokeObjectURL(photoPreviewUrl.value)
    photoPreviewUrl.value = ''
  }

  function clearPhoto() {
    releasePreview()
    photoFile.value = null
    uploadedPhotoUrl = ''
    photoError.value = ''
    photoFieldRef.value?.reset?.()
  }

  function pickPhotoFile(file) {
    releasePreview()
    uploadedPhotoUrl = ''
    photoFile.value = file
    photoPreviewUrl.value = URL.createObjectURL(file)
    photoError.value = ''
  }

  function ensureDraft(item) {
    if (!drafts[item.assignment_id]) {
      drafts[item.assignment_id] = {
        response_type: 'in_stock',
        price: null,
        quantity: 1,
        photo_url: '',
        wait_days: 1,
        expected_on: '',
        analog_name: '',
        analog_price: null,
        comment: ''
      }
    }
  }

  async function loadRequests(options) {
    const keepSuccess = options?.keepSuccess === true
    loading.value = true
    error.value = ''
    if (!keepSuccess) {
      successMessage.value = ''
      clearPhoto()
    }
    try {
      const { data } = await apiClient.get('/api/v1/surveys/seller/requests?status=pending')
      const list = Array.isArray(data) ? data : []
      requests.value = list
      for (const item of list) {
        ensureDraft(item)
      }
      if (list.length === 0) {
        currentIndex.value = 0
      } else if (currentIndex.value >= list.length) {
        currentIndex.value = list.length - 1
      }
    } catch (e) {
      error.value = normalizeApiError(e).message
    } finally {
      loading.value = false
    }
  }

  async function syncRequestsSilently() {
    if (syncing || submitting.value || loading.value) return
    syncing = true
    try {
      const activeId = currentRequest.value?.assignment_id
      const { data } = await apiClient.get('/api/v1/surveys/seller/requests?status=pending')
      if (submitting.value) return
      const list = Array.isArray(data) ? data : []
      requests.value = list
      for (const item of list) {
        ensureDraft(item)
      }
      if (activeId !== undefined && activeId !== null) {
        const nextIdx = list.findIndex((item) => item.assignment_id === activeId)
        if (nextIdx !== -1) {
          currentIndex.value = nextIdx
        } else if (list.length === 0) {
          currentIndex.value = 0
        } else if (currentIndex.value >= list.length) {
          currentIndex.value = list.length - 1
        }
      } else if (list.length === 0) {
        currentIndex.value = 0
      } else if (currentIndex.value >= list.length) {
        currentIndex.value = list.length - 1
      }
    } catch (_) {
      // silent background sync
    } finally {
      syncing = false
    }
  }

  function pollRequests() {
    if (typeof document !== 'undefined' && document.visibilityState === 'hidden') return
    syncRequestsSilently()
  }

  function onVisibilityChange() {
    if (typeof document !== 'undefined' && document.visibilityState === 'visible') {
      pollRequests()
    }
  }

  watch(lastSyncTick, () => {
    syncRequestsSilently()
  })

  function prevRequest() {
    if (requests.value.length <= 1) return
    clearPhoto()
    error.value = ''
    successMessage.value = ''
    currentIndex.value = (currentIndex.value - 1 + requests.value.length) % requests.value.length
  }

  function nextRequest() {
    if (requests.value.length <= 1) return
    clearPhoto()
    error.value = ''
    successMessage.value = ''
    currentIndex.value = (currentIndex.value + 1) % requests.value.length
  }

  async function submitResponse() {
    if (submitting.value || !currentRequest.value || isCurrentExpired.value) return
    const assignmentId = currentRequest.value.assignment_id
    const d = drafts[assignmentId]
    if (!d) return

    minExpectedOn.value = todayMsk()
    if (['out_of_stock', 'waiting'].includes(d.response_type) && !validExpectedOn(d.expected_on, minExpectedOn.value)) {
      error.value = 'Укажите сегодняшнюю или будущую дату ожидания по МСК.'
      return
    }

    submitting.value = true
    error.value = ''
    successMessage.value = ''
    try {
      let finalPhotoUrl = uploadedPhotoUrl || d.photo_url || ''
      if (
        (d.response_type === 'in_stock' || d.response_type === 'similar') &&
        photoFile.value &&
        !uploadedPhotoUrl
      ) {
        const formData = new FormData()
        formData.append('file', photoFile.value)
        const { data } = await apiClient.post('/api/v1/surveys/photos', formData, {
          headers: { 'Content-Type': 'multipart/form-data' }
        })
        uploadedPhotoUrl = data.photo_url
        finalPhotoUrl = uploadedPhotoUrl
      }

      const payload = {
        response_type: d.response_type,
        comment: d.comment?.trim() || null
      }
      if (d.response_type === 'in_stock') {
        payload.price = d.price
        payload.quantity = d.quantity
        payload.photo_url = finalPhotoUrl || null
      } else if (d.response_type === 'waiting') {
        payload.wait_days = d.wait_days
        if (d.expected_on) payload.expected_on = d.expected_on
      } else if (d.response_type === 'out_of_stock') {
        if (d.expected_on) payload.expected_on = d.expected_on
      } else if (d.response_type === 'similar') {
        payload.photo_url = finalPhotoUrl || null
        payload.analogs = [
          {
            name: d.analog_name,
            price: d.analog_price,
            photo_url: finalPhotoUrl || null
          }
        ]
      }

      await apiClient.post(`/api/v1/surveys/assignments/${assignmentId}/respond`, payload)
      clearPhoto()
      photoFieldRef.value?.reset?.()
      successMessage.value = 'Ответ отправлен покупателю!'
      await loadRequests({ keepSuccess: true })
    } catch (e) {
      const normalized = normalizeApiError(e)
      if (normalized.status === 410 || normalized.code === 'survey_expired') {
        error.value = normalized.message || 'Время ответа на этот запрос истекло (более 30 минут).'
      } else if (normalized.status === 413) {
        error.value = 'Файл превышает допустимый размер.'
      } else {
        error.value = normalized.message
      }
    } finally {
      submitting.value = false
    }
  }

  onMounted(() => {
    loadRequests()
    timerId = setInterval(() => {
      nowMs.value = Date.now()
    }, 1000)
    if (typeof window !== 'undefined') {
      pollTimerId = setInterval(pollRequests, getPollIntervalMs())
      window.addEventListener('focus', pollRequests)
      document.addEventListener('visibilitychange', onVisibilityChange)
    }
  })

  onBeforeUnmount(() => {
    if (timerId) {
      clearInterval(timerId)
      timerId = null
    }
    if (pollTimerId) {
      clearInterval(pollTimerId)
      pollTimerId = null
    }
    if (typeof window !== 'undefined') {
      window.removeEventListener('focus', pollRequests)
      document.removeEventListener('visibilitychange', onVisibilityChange)
    }
    releasePreview()
  })

  return {
    requests,
    currentIndex,
    currentRequest,
    currentDraft,
    loading,
    submitting,
    error,
    successMessage,
    formattedTimer,
    isCurrentExpired,
    isTimerUrgent,
    photoFieldRef,
    photoPreviewUrl,
    photoError,
    minExpectedOn,
    loadRequests,
    prevRequest,
    nextRequest,
    pickPhotoFile,
    clearPhoto,
    submitResponse
  }
}
