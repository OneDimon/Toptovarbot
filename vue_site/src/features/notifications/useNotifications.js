import { onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { normalizeApiError } from '../../shared/api/client'
import {
  fetchNotifications,
  markAllNotificationsRead,
  markNotificationRead
} from './api'
import { lastSyncTick, setUnreadCount, unreadCount } from './notificationsStore'

function isSafeInternalUrl(url) {
  return typeof url === 'string' && url.startsWith('/') && !url.startsWith('//')
}

export function useNotifications() {
  const router = useRouter()

  const items = ref([])
  const total = ref(0)
  const loading = ref(true)
  const error = ref('')
  const category = ref('')
  const unreadOnly = ref(false)
  const busyId = ref(null)
  const markingAll = ref(false)

  let activeRequestId = 0

  function buildParams() {
    const params = {}
    if (category.value) {
      params.category = category.value
    }
    if (unreadOnly.value) {
      params.unread_only = true
    }
    return params
  }

  function syncUnreadFromResponse(data) {
    if (data && data.unread_count !== undefined && data.unread_count !== null) {
      setUnreadCount(data.unread_count)
    }
  }

  async function loadNotifications({ silent = false } = {}) {
    const requestId = ++activeRequestId
    if (!silent) {
      loading.value = true
      error.value = ''
    }
    try {
      const data = await fetchNotifications(buildParams())
      if (requestId !== activeRequestId) return
      const list = Array.isArray(data?.items)
        ? data.items
        : (Array.isArray(data) ? data : [])
      items.value = list
      total.value = typeof data?.total === 'number' ? data.total : list.length
      error.value = ''
      syncUnreadFromResponse(data)
    } catch (err) {
      if (requestId !== activeRequestId) return
      if (!silent) {
        error.value = normalizeApiError(err).message
      }
    } finally {
      if (requestId === activeRequestId && (!silent || loading.value)) {
        loading.value = false
      }
    }
  }

  async function markRead(item) {
    if (!item || item.id === undefined || item.id === null) return
    if (item.is_read || busyId.value === item.id) return

    busyId.value = item.id
    error.value = ''
    try {
      const data = await markNotificationRead(item.id)
      items.value = items.value.map((entry) =>
        entry.id === item.id
          ? {
              ...entry,
              is_read: true,
              read_at: data?.read_at ?? entry.read_at ?? new Date().toISOString()
            }
          : entry
      )
      if (data && data.unread_count !== undefined && data.unread_count !== null) {
        setUnreadCount(data.unread_count)
      } else {
        setUnreadCount(unreadCount.value - 1)
      }
    } catch (err) {
      error.value = normalizeApiError(err).message
    } finally {
      if (busyId.value === item.id) {
        busyId.value = null
      }
    }
  }

  async function markAllRead() {
    if (markingAll.value) return
    markingAll.value = true
    error.value = ''
    try {
      const data = await markAllNotificationsRead()
      const nowIso = new Date().toISOString()
      items.value = items.value.map((entry) =>
        entry.is_read
          ? entry
          : { ...entry, is_read: true, read_at: entry.read_at ?? nowIso }
      )
      setUnreadCount(data?.unread_count ?? 0)
    } catch (err) {
      error.value = normalizeApiError(err).message
    } finally {
      markingAll.value = false
    }
  }

  async function openAction(item) {
    if (!item) return
    if (!item.is_read) {
      await markRead(item)
    }
    if (isSafeInternalUrl(item.action_url)) {
      await router.push(item.action_url)
    }
  }

  async function setUnreadFilter(flag) {
    unreadOnly.value = Boolean(flag)
    await loadNotifications()
  }

  watch(lastSyncTick, () => {
    loadNotifications({ silent: true })
  })

  onMounted(loadNotifications)

  return {
    items,
    total,
    unreadCount,
    loading,
    error,
    category,
    unreadOnly,
    busyId,
    markingAll,
    loadNotifications,
    markRead,
    markAllRead,
    openAction,
    setUnreadFilter
  }
}
