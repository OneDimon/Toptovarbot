import { ref } from 'vue'
import { fetchUnreadCount } from './api'

export const unreadCount = ref(0)

export function setUnreadCount(value) {
  const numeric = Number(value)
  unreadCount.value = Number.isFinite(numeric) ? Math.max(0, Math.floor(numeric)) : 0
}

export async function refreshUnreadCount() {
  try {
    const data = await fetchUnreadCount()
    const next =
      typeof data === 'number'
        ? data
        : (data?.unread_count ?? data?.count ?? 0)
    setUnreadCount(next)
    return unreadCount.value
  } catch (_) {
    return unreadCount.value
  }
}
