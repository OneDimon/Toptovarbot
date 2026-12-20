import { ref } from 'vue'
import { fetchNotifications, fetchUnreadCount } from './api'

export const unreadCount = ref(0)
export const liveToast = ref(null)
export const lastSyncTick = ref(0)

let initialized = false
let toastTimer = null
let inFlightRefresh = null

export function setUnreadCount(value) {
  const numeric = Number(value)
  unreadCount.value = Number.isFinite(numeric) ? Math.max(0, Math.floor(numeric)) : 0
}

export function dismissLiveToast() {
  if (toastTimer) {
    clearTimeout(toastTimer)
    toastTimer = null
  }
  liveToast.value = null
}

export function triggerLiveToast(item) {
  if (toastTimer) {
    clearTimeout(toastTimer)
    toastTimer = null
  }
  if (!item) {
    liveToast.value = null
    return
  }
  liveToast.value = {
    id: item.id ?? null,
    title: item.title || 'Новое уведомление',
    body: item.body || '',
    action_url: item.action_url || '',
    action_label: item.action_label || ''
  }
  toastTimer = setTimeout(() => {
    toastTimer = null
    liveToast.value = null
  }, 7000)
}

export function resetNotificationsState() {
  unreadCount.value = 0
  initialized = false
  dismissLiveToast()
}

export function refreshUnreadCount({ notifyOnIncrease = false } = {}) {
  if (inFlightRefresh) return inFlightRefresh

  inFlightRefresh = (async () => {
    try {
      const data = await fetchUnreadCount()
      const prev = unreadCount.value
      const wasInitialized = initialized
      const raw =
        typeof data === 'number'
          ? data
          : (data?.unread_count ?? data?.count ?? 0)
      setUnreadCount(raw)
      const next = unreadCount.value
      initialized = true

      if (notifyOnIncrease && wasInitialized && next > prev) {
        lastSyncTick.value += 1
        try {
          const notifData = await fetchNotifications({ unread_only: true, limit: 1 })
          const list = Array.isArray(notifData?.items)
            ? notifData.items
            : (Array.isArray(notifData) ? notifData : [])
          if (list[0]) {
            triggerLiveToast(list[0])
          }
        } catch (_) {
          // ignore toast fetch errors
        }
      }
      return unreadCount.value
    } catch (_) {
      return unreadCount.value
    } finally {
      inFlightRefresh = null
    }
  })()

  return inFlightRefresh
}
