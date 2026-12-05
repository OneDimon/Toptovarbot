import { reactive } from 'vue'
import { getMe, loginTelegramWebApp } from './api/auth'

export const sessionState = reactive({
  user: null,
  loaded: false,
  loading: false,
  telegramLoginError: ''
})

export async function signInWithTelegram(initData) {
  sessionState.telegramLoginError = ''
  try {
    const authenticated = await loginTelegramWebApp(initData)
    const userId = authenticated.user?.user_id
    const user = await getMe()
    if (userId == null || user?.user_id !== userId) {
      throw new Error('Telegram подтвердил вход, но сессия не открылась. Откройте приложение заново.')
    }
    setSessionUser(user)
    return user
  } catch (error) {
    clearSession()
    sessionState.telegramLoginError = error.normalized?.message || error.message
    return null
  }
}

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
