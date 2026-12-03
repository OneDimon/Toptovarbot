<template>
  <section class="tt-card tt-login">
    <h1 class="tt-title">Вход в Toptovar</h1>
    <p class="tt-subtitle">
      Авторизуйтесь через Telegram, чтобы продолжить работу с кабинетом.
    </p>

    <LoadingState v-if="autoLoggingIn" message="Выполняем вход через Telegram Mini App..." />

    <ErrorState
      v-else-if="errorMessage"
      title="Ошибка входа"
      :message="errorMessage"
      @retry="handleRetry"
    />

    <div v-else-if="botLogin" class="tt-bot-login">
      <p class="tt-bot-login__hint">
        Откройте бота в Telegram и подтвердите вход:
      </p>
      <a
        :href="botLogin.deep_link"
        target="_blank"
        rel="noopener noreferrer"
        class="tt-btn tt-btn--primary"
      >
        Открыть Telegram
      </a>
      <p class="tt-bot-login__status">
        Ожидаем подтверждение...
      </p>
      <button
        type="button"
        class="tt-btn tt-btn--secondary"
        :disabled="cancelling"
        @click="handleCancel"
      >
        {{ cancelling ? 'Отмена...' : 'Отменить' }}
      </button>
    </div>

    <div v-else class="tt-login-actions">
      <button
        type="button"
        class="tt-btn tt-btn--primary"
        :disabled="starting"
        @click="isMiniApp ? runMiniAppLogin() : handleStartBotLogin()"
      >
        {{ starting ? 'Создаём ссылку...' : 'Войти через Telegram' }}
      </button>
    </div>
  </section>
</template>

<script>
import { onBeforeUnmount, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import LoadingState from '../shared/ui/LoadingState.vue'
import ErrorState from '../shared/ui/ErrorState.vue'
import {
  cancelBotLogin,
  pollBotLogin,
  startBotLogin
} from '../shared/api/auth'
import { fetchSession, sessionState, signInWithTelegram } from '../shared/session'
import { getInitData, isTelegramWebApp } from '../platform/telegram'

export default {
  name: 'LoginView',
  components: {
    LoadingState,
    ErrorState
  },
  setup() {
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
}
</script>

<style scoped>
.tt-card {
  max-width: 440px;
  margin: 40px auto;
  padding: 24px;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 16px;
}

.tt-title {
  margin: 0 0 8px;
  font-size: 22px;
  font-weight: 700;
}

.tt-subtitle {
  margin: 0 0 24px;
  font-size: 14px;
  color: #64748b;
}

.tt-bot-login,
.tt-login-actions {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.tt-bot-login__hint,
.tt-bot-login__status {
  margin: 0;
  font-size: 14px;
  color: #475569;
}

.tt-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 12px 16px;
  border-radius: 10px;
  font-size: 15px;
  font-weight: 600;
  text-decoration: none;
  cursor: pointer;
  border: none;
}

.tt-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.tt-btn--primary {
  background: #2563eb;
  color: #ffffff;
}

.tt-btn--secondary {
  background: #f1f5f9;
  color: #0f172a;
}
</style>
