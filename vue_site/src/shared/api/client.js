import axios from 'axios'

function getCookie(name) {
  if (typeof document === 'undefined') return ''
  const match = document.cookie.match(new RegExp('(?:^|; )' + name.replace(/([.$?*|{}()[\]\\/+^])/g, '\\$1') + '=([^;]*)'))
  return match ? decodeURIComponent(match[1]) : ''
}

export function generateUuid() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0
    const v = c === 'x' ? r : (r & 0x3) | 0x8
    return v.toString(16)
  })
}

const MUTATION_METHODS = new Set(['post', 'put', 'patch', 'delete'])

export function normalizeApiError(error) {
  if (error && error.normalized) {
    return error.normalized
  }
  const response = error && error.response
  const data = response && response.data
  if (data && data.error && typeof data.error === 'object') {
    return {
      code: data.error.code || 'API_ERROR',
      message: data.error.message || 'Ошибка сервера',
      details: data.error.details || null,
      status: response.status
    }
  }
  if (response) {
    return {
      code: `HTTP_${response.status}`,
      message: (data && data.message) || response.statusText || 'Ошибка запроса',
      details: data || null,
      status: response.status
    }
  }
  return {
    code: 'NETWORK_ERROR',
    message: (error && error.message) || 'Не удалось связаться с сервером',
    details: null,
    status: 0
  }
}

export const apiClient = axios.create({
  baseURL: process.env.VUE_APP_API_BASE || '',
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json'
  }
})

apiClient.interceptors.request.use((config) => {
  const nextConfig = { ...config, headers: { ...(config.headers || {}) } }
  const csrfToken = getCookie('tt_csrf')
  if (csrfToken) {
    nextConfig.headers['X-TT-CSRF'] = csrfToken
  }
  const method = (nextConfig.method || 'get').toLowerCase()
  if (MUTATION_METHODS.has(method) && !nextConfig.headers['Idempotency-Key']) {
    nextConfig.headers['Idempotency-Key'] = generateUuid()
  }
  return nextConfig
})

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const normalized = normalizeApiError(error)
    const wrapped = error instanceof Error ? error : new Error(normalized.message)
    wrapped.normalized = normalized
    return Promise.reject(wrapped)
  }
)
