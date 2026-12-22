import { apiClient, generateUuid } from '../../shared/api/client'

export async function fetchChats() {
  const { data } = await apiClient.get('/api/v1/chats')
  return data
}

export async function openDirectChat(sellerId) {
  const { data } = await apiClient.post('/api/v1/chats/direct', {
    seller_id: Number(sellerId)
  })
  return data
}

export async function fetchChatMessages(roomId, params = {}) {
  const { data } = await apiClient.get(`/api/v1/chats/${roomId}/messages`, { params })
  return data
}

export async function sendChatMessage(roomId, body, idempotencyKey = '') {
  const key = idempotencyKey || generateUuid()
  const { data } = await apiClient.post(
    `/api/v1/chats/${roomId}/messages`,
    { body },
    { headers: { 'Idempotency-Key': key } }
  )
  return data
}
