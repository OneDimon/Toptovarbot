import { onBeforeUnmount, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  cancelBotLogin,
  pollBotLogin,
  startBotLogin
} from '../shared/api/auth'
import { fetchSession, sessionState, signInWithTelegram } from '../shared/session'
import { getInitData, isTelegramWebApp } from '../platform/telegram'

export function useLogin() {
  const route = useRoute()
  const router = useRouter()
  const isMiniApp = isTelegramWebApp()

  const autoLoggingIn = ref(false)
  const starting = ref(false)
  const cancelling = ref(false)
  const errorMessage = ref(isMiniApp ? sessionState.telegramLoginError : '')
  const botLogin = ref(null)
  let pollTimer = null

  const stopPolling = () => {
    if (pollTimer) {
      clearInterval(pollTimer)
      pollTimer = null
    }
  }

  const completeLogin = async (user) => {
    stopPolling()
    if (!user) {
      throw new Error('Не удалось открыть сессию. Попробуйте войти снова.')
    }
    await router.replace({ name: 'Login', query: route.query, force: true })
  }

  const runMiniAppLogin = async () => {
    autoLoggingIn.value = true
    errorMessage.value = ''
    try {
      const user = await signInWithTelegram(getInitData())
      if (user) {
        await completeLogin(user)
      } else {
        errorMessage.value = sessionState.telegramLoginError
      }
    } catch (err) {
      errorMessage.value = (err.normalized && err.normalized.message) || 'Не удалось войти через Mini App'
    } finally {
      autoLoggingIn.value = false
    }
  }

  const startPolling = (requestId) => {
    stopPolling()
    pollTimer = setInterval(async () => {
      try {
        const res = await pollBotLogin(requestId)
        if (res.status === 'confirmed' || res.status === 'completed') {
          await completeLogin(await fetchSession(true))
        } else if (res.status === 'expired' || res.status === 'cancelled') {
          stopPolling()
          botLogin.value = null
          errorMessage.value = res.status === 'expired'
            ? 'Время ожидания входа истекло. Попробуйте снова.'
            : 'Вход отменён.'
        }
      } catch (err) {
        stopPolling()
        errorMessage.value = (err.normalized && err.normalized.message) || 'Ошибка проверки статуса входа'
      }
    }, 2000)
  }

  const handleStartBotLogin = async () => {
    starting.value = true
    errorMessage.value = ''
    try {
      const res = await startBotLogin()
      botLogin.value = res
      startPolling(res.request_id)
    } catch (err) {
      errorMessage.value = (err.normalized && err.normalized.message) || 'Не удалось начать вход через Telegram'
    } finally {
      starting.value = false
    }
  }

  const handleCancel = async () => {
    if (!botLogin.value) return
    cancelling.value = true
    stopPolling()
    try {
      await cancelBotLogin(botLogin.value.request_id)
    } catch (_) {
      // Игнорируем ошибку отмены, сбрасываем локальное состояние
    } finally {
      botLogin.value = null
      cancelling.value = false
    }
  }

  const handleRetry = () => {
    errorMessage.value = ''
    botLogin.value = null
    if (isMiniApp) {
      runMiniAppLogin()
    }
  }

  onBeforeUnmount(() => {
    stopPolling()
  })

  return {
    isMiniApp,
    autoLoggingIn,
    starting,
    cancelling,
    errorMessage,
    botLogin,
    runMiniAppLogin,
    handleStartBotLogin,
    handleCancel,
    handleRetry
  }
}
