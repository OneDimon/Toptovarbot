import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { generateUuid, normalizeApiError } from '../../shared/api/client'
import { fetchChatMessages, sendChatMessage } from './api'

const POLL_INTERVAL_MS = 5000
const PAGE_LIMIT = 50
const LOAD_MORE_SCROLL_THRESHOLD_PX = 60

export function useChatRoom() {
  const route = useRoute()
  const roomId = computed(() => Number(route.params.roomId))

  const messagesContainerRef = ref(null)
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

  function isNearBottom() {
    const el = messagesContainerRef.value
    if (!el) return true
    return el.scrollHeight - el.scrollTop - el.clientHeight < 80
  }

  async function scrollToBottom() {
    await nextTick()
    const el = messagesContainerRef.value
    if (el) {
      el.scrollTop = el.scrollHeight
    }
  }

  async function loadInitial(silent = false) {
    if (!roomId.value) return
    const stickBottom = silent ? isNearBottom() : true
    if (!silent) {
      loading.value = true
      error.value = ''
    }
    try {
      const data = await fetchChatMessages(roomId.value, { limit: PAGE_LIMIT })
      if (unmounted) return
      room.value = data?.room || null
      const incoming = Array.isArray(data?.items) ? data.items : []
      if (silent && messages.value.length > 0) {
        const seen = new Set(messages.value.map((m) => m.id))
        const fresh = incoming.filter((m) => !seen.has(m.id))
        if (fresh.length) {
          messages.value = [...messages.value, ...fresh]
          if (stickBottom) await scrollToBottom()
        }
      } else {
        messages.value = incoming
        hasMore.value = Boolean(data?.has_more)
        nextBeforeId.value = data?.next_before_id ?? null
        await scrollToBottom()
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
    const el = messagesContainerRef.value
    const prevScrollHeight = el ? el.scrollHeight : 0
    const prevScrollTop = el ? el.scrollTop : 0
    try {
      const data = await fetchChatMessages(roomId.value, {
        before_id: nextBeforeId.value,
        limit: PAGE_LIMIT
      })
      const older = Array.isArray(data?.items) ? data.items : []
      const seen = new Set(messages.value.map((m) => m.id))
      const uniqueOlder = older.filter((m) => !seen.has(m.id))
      messages.value = [...uniqueOlder, ...messages.value]
      hasMore.value = Boolean(data?.has_more)
      nextBeforeId.value = data?.next_before_id ?? null
      await nextTick()
      if (el) {
        el.scrollTop = el.scrollHeight - prevScrollHeight + prevScrollTop
      }
    } catch (err) {
      error.value = normalizeApiError(err).message
    } finally {
      loadingMore.value = false
    }
  }

  function onMessagesScroll() {
    const el = messagesContainerRef.value
    if (!el || loading.value || loadingMore.value || !hasMore.value) return
    if (el.scrollTop <= LOAD_MORE_SCROLL_THRESHOLD_PX) {
      loadEarlier()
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
      await scrollToBottom()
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
    hasMore.value = false
    nextBeforeId.value = null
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
    messagesContainerRef,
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
    onMessagesScroll,
    submitMessage,
    formatTime
  }
}
