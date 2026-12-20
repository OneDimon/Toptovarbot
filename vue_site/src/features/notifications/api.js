import { apiClient } from '../../shared/api/client'

export async function fetchNotifications(params = {}) {
  const { data } = await apiClient.get('/api/v1/notifications', { params })
  return data
}

export async function fetchUnreadCount() {
  const { data } = await apiClient.get('/api/v1/notifications/unread-count')
  return data
}

export async function markNotificationRead(id) {
  const { data } = await apiClient.post(
    `/api/v1/notifications/${encodeURIComponent(id)}/read`
  )
  return data
}

export async function markAllNotificationsRead() {
  const { data } = await apiClient.post('/api/v1/notifications/read-all')
  return data
}
