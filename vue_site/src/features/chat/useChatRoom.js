import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { generateUuid, normalizeApiError } from '../../shared/api/client'
import { fetchChatMessages, sendChatMessage } from './api'

const POLL_INTERVAL_MS = 5000

export function useChatRoom() {
  const route = useRoute()
  const roomId = computed(() => Number(route.params.roomId))

  const loading = ref(true)
  const loadingMore = ref(false)
  const sending = ref(false)
  const error = ref('')
  const sendError = ref('')
  const room = ref(null)
  const messages = ref([])
  const hasMore = ref(false)
  const nextBeforeId = ref(null)
  const draft = ref('')

  let pollTimer = null
  let unmounted = false
  let pendingIdempotencyKey = ''

  async function loadInitial(silent = false) {
    if (!roomId.value) return
    if (!silent) {
      loading.value = true
      error.value = ''
    }
    try {
      const data = await fetchChatMessages(roomId.value, { limit: 50 })
      if (unmounted) return
      room.value = data?.room || null
      const incoming = Array.isArray(data?.items) ? data.items : []
      if (silent && messages.value.length > 0) {
        const seen = new Set(messages.value.map((m) => m.id))
        const fresh = incoming.filter((m) => !seen.has(m.id))
        if (fresh.length) {
          messages.value = [...messages.value, ...fresh]
        }
      } else {
        messages.value = incoming
        hasMore.value = Boolean(data?.has_more)
        nextBeforeId.value = data?.next_before_id ?? null
      }
    } catch (err) {
      if (!silent) {
        error.value = normalizeApiError(err).message
      }
    } finally {
      if (!silent && !unmounted) {
        loading.value = false
      }
    }
  }

  async function loadEarlier() {
    if (loadingMore.value || !hasMore.value || !nextBeforeId.value) return
    loadingMore.value = true
    try {
      const data = await fetchChatMessages(roomId.value, {
        before_id: nextBeforeId.value,
        limit: 50
      })
      const older = Array.isArray(data?.items) ? data.items : []
      const seen = new Set(messages.value.map((m) => m.id))
      const uniqueOlder = older.filter((m) => !seen.has(m.id))
      messages.value = [...uniqueOlder, ...messages.value]
      hasMore.value = Boolean(data?.has_more)
      nextBeforeId.value = data?.next_before_id ?? null
    } catch (err) {
      error.value = normalizeApiError(err).message
    } finally {
      loadingMore.value = false
    }
  }

  async function submitMessage() {
    const text = String(draft.value || '').trim()
    if (!text || sending.value) return
    sending.value = true
    sendError.value = ''
    if (!pendingIdempotencyKey) {
      pendingIdempotencyKey = generateUuid()
    }
    try {
      const res = await sendChatMessage(roomId.value, text, pendingIdempotencyKey)
      const created = res?.message
      if (created && !messages.value.some((m) => m.id === created.id)) {
        messages.value = [...messages.value, created]
      }
      draft.value = ''
      pendingIdempotencyKey = ''
    } catch (err) {
      sendError.value = normalizeApiError(err).message
    } finally {
      sending.value = false
    }
  }

  function formatTime(value) {
    if (!value) return ''
    const parsed = new Date(value)
    if (Number.isNaN(parsed.getTime())) return ''
    return parsed.toLocaleTimeString('ru-RU', {
      hour: '2-digit',
      minute: '2-digit'
    })
  }

  function startPolling() {
    stopPolling()
    pollTimer = setInterval(() => {
      if (typeof document !== 'undefined' && document.hidden) return
      loadInitial(true)
    }, POLL_INTERVAL_MS)
  }

  function stopPolling() {
    if (pollTimer !== null) {
      clearInterval(pollTimer)
      pollTimer = null
    }
  }

  watch(roomId, () => {
    draft.value = ''
    pendingIdempotencyKey = ''
    messages.value = []
    loadInitial(false)
  })

  onMounted(() => {
    loadInitial(false)
    startPolling()
  })

  onBeforeUnmount(() => {
    unmounted = true
    stopPolling()
  })

  return {
    loading,
    loadingMore,
    sending,
    error,
    sendError,
    room,
    messages,
    hasMore,
    draft,
    loadInitial,
    loadEarlier,
    submitMessage,
    formatTime
  }
}
