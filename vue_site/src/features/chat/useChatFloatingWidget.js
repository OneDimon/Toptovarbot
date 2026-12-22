import { nextTick, onBeforeUnmount, ref } from 'vue'
import { useRouter } from 'vue-router'
import { generateUuid, normalizeApiError } from '../../shared/api/client'
import { fetchChatMessages, fetchChats, sendChatMessage } from './api'

const POLL_INTERVAL_MS = 5000
const PAGE_LIMIT = 50
const LOAD_MORE_SCROLL_THRESHOLD_PX = 60

export function useChatFloatingWidget() {
  const router = useRouter()

  const isOpen = ref(false)
  const activeRoomId = ref(null)

  const loadingList = ref(false)
  const listError = ref('')
  const community = ref(null)
  const directRooms = ref([])

  const messagesContainerRef = ref(null)
  const loadingRoom = ref(false)
  const loadingMore = ref(false)
  const sending = ref(false)
  const roomError = ref('')
  const sendError = ref('')
  const activeRoom = ref(null)
  const messages = ref([])
  const hasMore = ref(false)
  const nextBeforeId = ref(null)
  const draft = ref('')

  let pollTimer = null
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

  function stopPolling() {
    if (pollTimer !== null) {
      clearInterval(pollTimer)
      pollTimer = null
    }
  }

  function startPolling() {
    stopPolling()
    pollTimer = setInterval(() => {
      if (!isOpen.value || !activeRoomId.value) return
      if (typeof document !== 'undefined' && document.hidden) return
      loadRoomMessages(activeRoomId.value, true)
    }, POLL_INTERVAL_MS)
  }

  async function loadList() {
    loadingList.value = true
    listError.value = ''
    try {
      const data = await fetchChats()
      community.value = data?.community || null
      directRooms.value = Array.isArray(data?.direct) ? data.direct : []
    } catch (err) {
      listError.value = normalizeApiError(err).message
    } finally {
      loadingList.value = false
    }
  }

  async function loadRoomMessages(roomId, silent = false) {
    if (!roomId) return
    const stickBottom = silent ? isNearBottom() : true
    if (!silent) {
      loadingRoom.value = true
      roomError.value = ''
    }
    try {
      const data = await fetchChatMessages(roomId, { limit: PAGE_LIMIT })
      if (activeRoomId.value !== roomId) return
      activeRoom.value = data?.room || null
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
        roomError.value = normalizeApiError(err).message
      }
    } finally {
      if (!silent) {
        loadingRoom.value = false
      }
    }
  }

  async function loadEarlier() {
    if (!activeRoomId.value || loadingMore.value || !hasMore.value || !nextBeforeId.value) return
    loadingMore.value = true
    const el = messagesContainerRef.value
    const prevScrollHeight = el ? el.scrollHeight : 0
    const prevScrollTop = el ? el.scrollTop : 0
    try {
      const data = await fetchChatMessages(activeRoomId.value, {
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
      roomError.value = normalizeApiError(err).message
    } finally {
      loadingMore.value = false
    }
  }

  function onMessagesScroll() {
    const el = messagesContainerRef.value
    if (!el || loadingRoom.value || loadingMore.value || !hasMore.value) return
    if (el.scrollTop <= LOAD_MORE_SCROLL_THRESHOLD_PX) {
      loadEarlier()
    }
  }

  async function submitMessage() {
    const text = String(draft.value || '').trim()
    if (!text || !activeRoomId.value || sending.value) return
    sending.value = true
    sendError.value = ''
    if (!pendingIdempotencyKey) {
      pendingIdempotencyKey = generateUuid()
    }
    try {
      const res = await sendChatMessage(activeRoomId.value, text, pendingIdempotencyKey)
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

  function toggleWidget() {
    isOpen.value = !isOpen.value
    if (isOpen.value) {
      if (activeRoomId.value) {
        loadRoomMessages(activeRoomId.value, false)
        startPolling()
      } else {
        loadList()
      }
    } else {
      stopPolling()
    }
  }

  function closeWidget() {
    isOpen.value = false
    stopPolling()
  }

  function selectRoom(roomId) {
    activeRoomId.value = roomId
    activeRoom.value = null
    messages.value = []
    hasMore.value = false
    nextBeforeId.value = null
    draft.value = ''
    sendError.value = ''
    pendingIdempotencyKey = ''
    loadRoomMessages(roomId, false)
    startPolling()
  }

  function backToList() {
    stopPolling()
    activeRoomId.value = null
    activeRoom.value = null
    messages.value = []
    draft.value = ''
    sendError.value = ''
    loadList()
  }

  function openFullPage() {
    const target = activeRoomId.value ? `/chats/${activeRoomId.value}` : '/chats'
    closeWidget()
    router.push(target)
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

  onBeforeUnmount(stopPolling)

  return {
    isOpen,
    activeRoomId,
    loadingList,
    listError,
    community,
    directRooms,
    messagesContainerRef,
    loadingRoom,
    loadingMore,
    sending,
    roomError,
    sendError,
    activeRoom,
    messages,
    hasMore,
    draft,
    toggleWidget,
    closeWidget,
    loadList,
    selectRoom,
    backToList,
    loadEarlier,
    onMessagesScroll,
    submitMessage,
    openFullPage,
    formatTime
  }
}
