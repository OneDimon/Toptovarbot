import { reactive } from 'vue'
import { getMe } from './api/auth'

export const sessionState = reactive({
  user: null,
  loaded: false,
  loading: false
})

export async function fetchSession(force = false) {
  if (sessionState.loaded && !force) {
    return sessionState.user
  }
  sessionState.loading = true
  try {
    const user = await getMe()
    sessionState.user = user
    sessionState.loaded = true
    return user
  } catch (err) {
    if (err && err.normalized && err.normalized.status === 401) {
      sessionState.user = null
      sessionState.loaded = true
      return null
    }
    throw err
  } finally {
    sessionState.loading = false
  }
}

export function setSessionUser(user) {
  sessionState.user = user
  sessionState.loaded = true
}

export function clearSession() {
  sessionState.user = null
  sessionState.loaded = true
}
