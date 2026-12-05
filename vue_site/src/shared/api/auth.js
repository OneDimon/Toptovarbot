import { apiClient } from './client'

export async function getMe() {
  const { data } = await apiClient.get('/api/v1/me')
  return data
}

export async function loginTelegramWebApp(initData) {
  const { data } = await apiClient.post('/api/v1/auth/telegram-webapp', {
    init_data: initData
  })
  return data
}

export async function startBotLogin() {
  const { data } = await apiClient.post('/api/v1/auth/bot-login')
  return data
}

export async function pollBotLogin(requestId) {
  const { data } = await apiClient.get(`/api/v1/auth/bot-login/${encodeURIComponent(requestId)}`)
  return data
}

export async function cancelBotLogin(requestId) {
  const { data } = await apiClient.post(`/api/v1/auth/bot-login/${encodeURIComponent(requestId)}/cancel`)
  return data
}

export async function logout() {
  const { data } = await apiClient.post('/api/v1/auth/logout')
  return data
}

export async function submitOnboarding(payload) {
  const { data } = await apiClient.post('/api/v1/me/onboarding', payload)
  return data
}

export async function updateRole(role) {
  const { data } = await apiClient.patch('/api/v1/me/role', { role })
  return data
}

export async function updateCity(city) {
  const { data } = await apiClient.patch('/api/v1/me/city', { city })
  return data
}
